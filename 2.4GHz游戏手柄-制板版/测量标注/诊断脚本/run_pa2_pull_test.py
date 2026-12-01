"""Temporary PA2 weak-pull continuity test, with timed automatic restoration.
Only input pull-up/down modes are used; no push-pull drive and no Flash writes.
"""
import datetime
import hashlib
import json
import queue
import threading
import time
from run_adc_diag import (
    BASE, IMAGE, Commander, DBG_CR, GPIOA_CRL, GPIOB_BRR, GPIOB_ODR,
    DMA_CCR1, RCC_CR, RCC_CFGR, HSION, HSIRDY, HSEON, PLLON, PLLRDY,
)


def measured_value(stage, c, report, timeout=600):
    print('WAIT_DMM_' + stage.upper() + ': enter measured volts, or abort; auto-restore after timeout.', flush=True)
    q = queue.Queue()
    def reader():
        try:
            q.put(input())
        except Exception as error:
            q.put(error)
    threading.Thread(target=reader, daemon=True).start()
    deadline = time.monotonic() + timeout
    checks = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('DMM response deadline; restoring')
        try:
            value = q.get(timeout=min(0.8, remaining))
        except queue.Empty:
            value = None
        state = {'status': c.command('status').strip(),
                 'CRL': c.read(GPIOA_CRL), 'ODR': c.read(0x4001080c),
                 'IDR': c.read(0x40010808), 'DBG_CR': c.read(DBG_CR)}
        checks += 1
        report[stage + '_live_state'] = state
        report[stage + '_verified_checks'] = checks
        assert 'Halted' in state['status'], 'Target resumed/reset during measurement'
        assert state['CRL'] & 0xf00 == 0x800, 'PA2 mode changed during measurement'
        assert bool(state['ODR'] & 4) == (stage == 'pullup')
        assert state['DBG_CR'] & 0x100, 'Watchdog freeze was lost'
        if value is not None:
            break
    if isinstance(value, Exception):
        raise value
    value = value.strip()
    if value.lower() == 'abort':
        raise RuntimeError('User aborted; restoring')
    return value  # Preserve ranges or comments exactly; do not invent a scalar.


def main():
    report = {'stamp': datetime.datetime.now().strftime('%Y%m%d-%H%M%S'), 'test': 'PA2_weak_pull_meter_comparison'}
    c = Commander(frequency=100000)
    started = False
    expected = IMAGE.read_bytes()
    dbg_before = None
    try:
        print(c.command('status'), flush=True)
        pre = BASE / (report['stamp'] + '-pull-before.bin')
        c.command(f'savemem 0x08000000 {len(expected)} {pre.as_posix()}')
        assert pre.read_bytes() == expected
        dbg_before = c.read(DBG_CR)
        assert c.read(GPIOB_ODR) & 0x300 == 0
        started = True
        c.write(DBG_CR, dbg_before | 0x100)
        c.require_bits(DBG_CR, 0x100, 0x100)
        c.command('halt')
        assert 'Halted' in c.command('status')
        c.write(GPIOB_BRR, 0x300)
        c.write(DMA_CCR1, 0)
        c.write(0x40012408, 0)
        c.write(0x40012808, 0)
        c.write(RCC_CR, c.read(RCC_CR) | HSION)
        c.require_bits(RCC_CR, HSIRDY, HSIRDY)
        c.write(RCC_CFGR, c.read(RCC_CFGR) & ~3)
        c.require_bits(RCC_CFGR, 0xc, 0)
        c.write(RCC_CR, c.read(RCC_CR) & ~(PLLON | HSEON | (1 << 19)))
        c.require_bits(RCC_CR, PLLRDY, 0)
        c.write(RCC_CFGR, 2 << 14)

        # PA2 ODR=0, CNF=10 MODE=00: weak pull-down input, never output drive.
        c.write(0x40010814, 1 << 2)
        c.write(GPIOA_CRL, (c.read(GPIOA_CRL) & ~(0xf << 8)) | (8 << 8))
        assert c.read(GPIOA_CRL) & (0xf << 8) == 8 << 8
        assert c.read(0x4001080c) & (1 << 2) == 0
        report['pulldown_registers'] = {'CRL': c.read(GPIOA_CRL), 'ODR': c.read(0x4001080c), 'IDR': c.read(0x40010808)}
        report['pulldown_meter_V'] = measured_value('pulldown', c, report)

        # Same input mode, ODR=1: internal weak pull-up.
        c.write(0x40010810, 1 << 2)
        assert c.read(GPIOA_CRL) & (0xf << 8) == 8 << 8
        assert c.read(0x4001080c) & (1 << 2)
        report['pullup_registers'] = {'CRL': c.read(GPIOA_CRL), 'ODR': c.read(0x4001080c), 'IDR': c.read(0x40010808)}
        report['pullup_meter_V'] = measured_value('pullup', c, report)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        try:
            if started:
                c.command('reset sysresetreq')
                c.command('sleep 1000')
                status = c.command('status')
                if 'Halted' in status:
                    c.command('continue')
                    c.command('sleep 500')
                    status = c.command('status')
                c.write(DBG_CR, dbg_before)
                # Reset recovery can transiently invalidate MEM-AP reads.
                # Reconnect conservatively before claiming image restoration.
                c.close()
                c2 = Commander(frequency=100000)
                after = BASE / (report['stamp'] + '-pull-after.bin')
                try:
                    status = c2.command('status')
                    c2.command(f'savemem 0x08000000 {len(expected)} {after.as_posix()}')
                    actual = after.read_bytes()
                    report['restored'] = {'status': status.strip(), 'flash_unchanged': actual == expected,
                                          'sha256': hashlib.sha256(actual).hexdigest(), 'RCC_CR': c2.read(RCC_CR),
                                          'GPIOA_CRL': c2.read(GPIOA_CRL)}
                    assert actual == expected and 'Running' in status
                finally:
                    report['restore_commands'] = c2.records
                    c2.close()
        finally:
            report['commands'] = c.records
            (BASE / (report['stamp'] + '-pull-report.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
            c.close()
            print(json.dumps({k:v for k,v in report.items() if k != 'commands'}, indent=2), flush=True)


if __name__ == '__main__':
    main()
