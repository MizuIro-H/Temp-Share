"""Measure actual timer clocks against host monotonic time; no Flash writes."""
import datetime
import hashlib
import json
import time
from pathlib import Path

from run_adc_diag import Commander, IMAGE

BASE = Path(__file__).resolve().parent
CR = 0x40021000
CFGR = CR + 4
APB1RST = CR + 0x10
APB1EN = CR + 0x1c
DBG = 0xe0042004
TIM = 0x40000000
TICKS = 0x2000010c  # Verified against current ELF with arm-none-eabi-nm.
KNOWN_SHA = 'f67f21fbecf4808b4c8a3abae5eb8169ce17cbd322957f5053728c6eaa11232b'


def state(c):
    return {'status': c.command('status').strip(), 'CR': c.read(CR),
            'CFGR': c.read(CFGR), 'APB1EN': c.read(APB1EN),
            'GPIOA_CRL': c.read(0x40010800)}


def select(c, source):
    c.write(CFGR, (c.read(CFGR) & ~3) | source)
    c.require_bits(CFGR, 12, source << 2)


def measure(c, name):
    before = state(c)
    c.write(TIM, 0)
    c.write(TIM + 0x0c, 0)  # No interrupt/DMA requests.
    c.write(TIM + 0x20, 0)  # No channel output.
    c.write(TIM + 0x28, 7999)
    c.write(TIM + 0x2c, 65535)
    c.write(TIM + 0x14, 1)  # UG: load prescaler.
    c.write(TIM + 0x10, 0)
    c.write(TIM + 0x24, 0)
    c.write(TIM, 1)
    a = time.perf_counter()
    n0 = c.read(TIM + 0x24) & 65535
    b = time.perf_counter()
    m0 = c.read(TICKS)
    time.sleep(1.2)
    d = time.perf_counter()
    n1 = c.read(TIM + 0x24) & 65535
    e = time.perf_counter()
    m1 = c.read(TICKS)
    enabled = c.read(TIM) & 1
    after = state(c)
    assert enabled and after['APB1EN'] & 1, 'Timer configuration lost/reset'
    assert before['CFGR'] == after['CFGR'], 'Clock source/dividers changed during sample'
    elapsed = (d + e - a - b) / 2
    counts = (n1 - n0) & 65535
    timer_hz = counts * 8000 / elapsed
    code = (after['CFGR'] >> 8) & 7
    apb1_div = 1 if code < 4 else 1 << (code - 3)
    hclk_hz = timer_hz * apb1_div / (1 if apb1_div == 1 else 2)
    ppre2 = (after['CFGR'] >> 11) & 7
    apb2_div = 1 if ppre2 < 4 else 1 << (ppre2 - 3)
    adc_div = (2, 4, 6, 8)[(after['CFGR'] >> 14) & 3]
    result = {'name': name, 'before': before, 'after': after,
              'host_seconds': elapsed, 'counter_start': n0, 'counter_end': n1,
              'timer_counts': counts, 'timer_input_hz': timer_hz,
              'estimated_hclk_hz': hclk_hz,
              'configured_adc_clock_hz': hclk_hz / apb2_div / adc_div,
              'ms_ticks_delta': (m1 - m0) & 0xffffffff}
    print('MEASURE ' + json.dumps(result), flush=True)
    return result


def pll_test(c, hse, report):
    select(c, 0)
    c.write(CR, c.read(CR) & ~(1 << 24))
    c.require_bits(CR, 1 << 25, 0)
    cfgr = c.read(CFGR)
    cfgr = (cfgr & ~((15 << 18) | (1 << 16) | (1 << 17))) | (7 << 18)
    if hse:
        cfgr |= 1 << 16
    c.write(CFGR, cfgr)
    c.write(CR, c.read(CR) | (1 << 24))
    cr = c.read(CR)
    for _ in range(8):
        if cr & (1 << 25):
            break
        time.sleep(0.05)
        cr = c.read(CR)
    name = 'PLL_HSE_x9' if hse else 'PLL_HSI_div2_x9'
    report['pll_locks'][name] = {'CR': cr, 'locked': bool(cr & (1 << 25))}
    if cr & (1 << 25):
        select(c, 2)
        report['measurements'].append(measure(c, name))
    select(c, 0)


def main():
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    report = {'stamp': stamp, 'test': 'TIM2_host_clock_measurement',
              'measurements': [], 'pll_locks': {}}
    expected = IMAGE.read_bytes()
    assert hashlib.sha256(expected).hexdigest() == KNOWN_SHA
    c = Commander(frequency=100000)
    modified = False
    dbg_before = None
    try:
        pre = BASE / (stamp + '-timer-before.bin')
        c.command(f'savemem 0x08000000 {len(expected)} {pre.as_posix()}')
        assert pre.read_bytes() == expected, 'Target image mismatch; no changes made'
        report['initial'] = state(c)
        assert report['initial']['APB1EN'] & 1 == 0, 'TIM2 is already in use'
        dbg_before = c.read(DBG)
        modified = True
        c.write(DBG, (dbg_before | 0x100) & ~0x800)
        assert c.read(DBG) & 0x900 == 0x100
        c.write(APB1EN, c.read(APB1EN) | 1)
        rst = c.read(APB1RST)
        c.write(APB1RST, rst | 1)
        c.write(APB1RST, rst & ~1)
        report['measurements'].append(measure(c, 'original_running'))
        c.command('halt')
        assert 'Halted' in c.command('status')
        report['measurements'].append(measure(c, 'original_halted'))
        c.write(CR, c.read(CR) | 1)
        c.require_bits(CR, 2, 2)
        select(c, 0)
        report['measurements'].append(measure(c, 'HSI_direct_halted'))
        c.write(CR, c.read(CR) | (1 << 16))
        if c.read(CR) & (1 << 17):
            select(c, 1)
            report['measurements'].append(measure(c, 'HSE_direct_halted'))
        pll_test(c, False, report)
        if c.read(CR) & (1 << 17):
            pll_test(c, True, report)
    except Exception as exc:
        report['error'] = repr(exc)
        raise
    finally:
        try:
            if modified:
                c.command('reset')
                c.command('sleep 500')
                if dbg_before is not None:
                    c.write(DBG, dbg_before)
                c.close()
                c2 = Commander(frequency=100000)
                try:
                    restored = BASE / (stamp + '-timer-after.bin')
                    c2.command(f'savemem 0x08000000 {len(expected)} {restored.as_posix()}')
                    actual = restored.read_bytes()
                    report['restored'] = state(c2)
                    report['restored']['flash_unchanged'] = actual == expected
                    report['restored']['sha256'] = hashlib.sha256(actual).hexdigest()
                    assert actual == expected
                    assert 'Running' in report['restored']['status']
                finally:
                    report['restore_commands'] = c2.records
                    c2.close()
        finally:
            report['commands'] = c.records
            c.close()
            destination = BASE / (stamp + '-timer-clock.json')
            destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
            summary = {k: v for k, v in report.items() if 'commands' not in k}
            print(json.dumps(summary, indent=2), flush=True)
            print('REPORT', destination, flush=True)


if __name__ == '__main__':
    main()
