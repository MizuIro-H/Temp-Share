"""Read-only simultaneous STM32 ADC and Windows XInput stick capture.
No clock/GPIO/Flash writes, no halt/reset; --run is required.
"""
from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes as w
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Any, Sequence


class Gamepad(ctypes.Structure):
    _fields_ = [('buttons', w.WORD), ('LT', w.BYTE), ('RT', w.BYTE),
                ('LX', ctypes.c_short), ('LY', ctypes.c_short),
                ('RX', ctypes.c_short), ('RY', ctypes.c_short)]


class State(ctypes.Structure):
    _fields_ = [('packet', w.DWORD), ('gamepad', Gamepad)]


def decode_adc_words(words: Sequence[int]) -> list[int]:
    if len(words) != 3:
        raise ValueError('Three DMA words are required for five halfwords')
    a, b, c = words
    return [a & 0xffff, (a >> 16) & 0xffff, b & 0xffff, (b >> 16) & 0xffff, c & 0xffff]


def probe_dump_path(stem: str) -> Path:
    path = Path(os.environ['LOCALAPPDATA']) / 'hermes' / 'cache' / 'scratch' / (stem+'-flash.bin')
    if not path.as_posix().isascii():
        raise ValueError('The interactive probe CLI requires an ASCII dump path')
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--seconds', type=int, default=300)
    parser.add_argument('--index', type=int, choices=range(4))
    args = parser.parse_args()
    if not args.run:
        print('No hardware access. Use --run only with the powered application ready.')
        return 0
    if not 10 <= args.seconds <= 600:
        parser.error('--seconds must be between 10 and 600')

    from run_adc_diag import Commander, IMAGE
    out = Path(__file__).resolve().parents[1] / '诊断原始记录'
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    stem = f'{stamp}-{os.getpid()}-stick-rotation'
    usb_path, adc_path = out / (stem+'-usb.jsonl'), out / (stem+'-adc.jsonl')
    metadata_path = out / (stem+'-meta.json')
    meta: dict[str, Any] = {'stamp': stamp, 'test': 'stick_rotation_readonly',
                            'requested_seconds': args.seconds, 'marks': [],
                            'usb_file': str(usb_path), 'adc_file': str(adc_path)}
    stop = threading.Event()
    counts = {'usb': 0, 'adc': 0, 'usb_errors': 0}
    c = None
    worker = None
    try:
        get_state: Any = ctypes.WinDLL('XInput1_4.dll').XInputGetState
        get_state.argtypes = [w.DWORD, ctypes.POINTER(State)]
        get_state.restype = w.DWORD
        connected = [i for i in range(4) if get_state(i, ctypes.byref(State())) == 0]
        meta['connected_indices'] = connected
        if args.index is None:
            if len(connected) != 1:
                raise RuntimeError(f'Expected one connected XInput controller, got {connected}')
            index = connected[0]
        else:
            index = args.index
            if index not in connected:
                raise RuntimeError(f'XInput index {index} is not connected')
        meta['index'] = index

        nm = 'C:/Users/mizuiroh/Applications/Arm-GNU-Toolchain/bin/arm-none-eabi-nm.exe'
        text = subprocess.run([nm, '-n', '--defined-only', str(IMAGE.with_suffix('.elf'))],
                              capture_output=True, text=True, check=True).stdout
        symbols = {}
        for line in text.splitlines():
            fields = line.split()
            if len(fields) >= 3 and fields[-1] in ('adc_raw', 'axes', 'ms_ticks'):
                symbols[fields[-1]] = int(fields[0], 16)
        assert all(k in symbols for k in ('adc_raw', 'axes', 'ms_ticks'))
        meta['symbols'] = symbols
        c = Commander(frequency=100000)
        meta['vector'] = c.read(4)
        assert meta['vector'] == 0x08000045, 'Not running the expected application'
        assert 'Running' in c.command('status')
        expected = IMAGE.read_bytes()
        flash = probe_dump_path(stem)
        flash.parent.mkdir(parents=True, exist_ok=True)
        meta['flash_dump_file'] = str(flash)
        c.command(f'savemem 0x08000000 {len(expected)} {flash.as_posix()}')
        actual = flash.read_bytes()
        meta['flash_match'] = actual == expected
        meta['flash_sha256'] = hashlib.sha256(actual).hexdigest()
        assert actual == expected, 'Installed firmware does not match the ELF/bin'
        meta['axes_before'] = [
            {'center': c.read(symbols['axes']+16*i),
             'span_lo': c.read(symbols['axes']+16*i+4),
             'span_hi': c.read(symbols['axes']+16*i+8),
             'invert': c.read(symbols['axes']+16*i+12) & 0xff}
            for i in range(4)]

        def adc_worker():
            assert c is not None
            try:
                with adc_path.open('x', encoding='utf-8') as stream:
                    due = time.monotonic()
                    while not stop.is_set():
                        before = time.monotonic()
                        words = [c.read(symbols['adc_raw']+4*i) for i in range(3)]
                        after = time.monotonic()
                        row = {'t': (before+after)/2, 'read_seconds': after-before,
                               'raw': decode_adc_words(words),
                               'ticks': c.read(symbols['ms_ticks']),
                               'RCC_CR': c.read(0x40021000)}
                        stream.write(json.dumps(row)+'\n')
                        counts['adc'] += 1
                        if counts['adc'] % 20 == 0:
                            stream.flush()
                        due += 0.05
                        stop.wait(max(0, due-time.monotonic()))
                meta['axes_after'] = [
                    {'center': c.read(symbols['axes']+16*i),
                     'span_lo': c.read(symbols['axes']+16*i+4),
                     'span_hi': c.read(symbols['axes']+16*i+8),
                     'invert': c.read(symbols['axes']+16*i+12) & 0xff}
                    for i in range(4)]
            except Exception as error:
                meta['adc_error'] = {'t': time.monotonic(), 'error': repr(error)}
                print('ADC_CAPTURE_ERROR '+repr(error), flush=True)
            finally:
                meta['swd_commands_tail'] = c.records[-15:]
                try:
                    if c.p.poll() is None:
                        c.close()
                except OSError as error:
                    meta['swd_close_error'] = repr(error)

        def operator_commands():
            for line in sys.stdin:
                command = line.strip()
                if command.lower() == 'stop':
                    stop.set()
                    return
                if command:
                    meta['marks'].append({'t': time.monotonic(), 'label': command})
                    print('MARK '+command, flush=True)

        worker = threading.Thread(target=adc_worker, daemon=True)
        worker.start()
        threading.Thread(target=operator_commands, daemon=True).start()
        start = time.monotonic()
        meta['monotonic_start'] = start
        print('CAPTURE_READY '+str(metadata_path), flush=True)
        due, progress = start, start+10
        with usb_path.open('x', encoding='utf-8') as stream:
            while not stop.is_set() and time.monotonic()-start < args.seconds:
                state: Any = State()
                result = get_state(index, ctypes.byref(state))
                now = time.monotonic()
                row = {'t': now, 'result': result}
                if result == 0:
                    row.update({'packet': state.packet,
                                **{field[0]: getattr(state.gamepad, field[0]) for field in Gamepad._fields_}})
                else:
                    counts['usb_errors'] += 1
                stream.write(json.dumps(row)+'\n')
                counts['usb'] += 1
                if counts['usb'] % 125 == 0:
                    stream.flush()
                if now >= progress:
                    print('CAPTURE_PROGRESS '+json.dumps(counts), flush=True)
                    progress = now+10
                due += 0.008
                stop.wait(max(0, due-time.monotonic()))
        meta['monotonic_end'] = time.monotonic()
    except Exception as error:
        meta['error'] = repr(error)
        print('CAPTURE_ERROR '+repr(error), flush=True)
    finally:
        stop.set()
        if worker is not None:
            worker.join(timeout=30)
            meta['adc_thread_finished'] = not worker.is_alive()
        elif c is not None and c.p.poll() is None:
            c.close()
        meta['counts'] = counts
        metadata_path.write_text(json.dumps(meta, indent=2), encoding='utf-8')
        print('CAPTURE_DONE '+json.dumps({'counts': counts, 'metadata': str(metadata_path),
                                        'error': meta.get('error'), 'adc_error': meta.get('adc_error')}), flush=True)
    return int('error' in meta)


if __name__ == '__main__':
    raise SystemExit(main())
