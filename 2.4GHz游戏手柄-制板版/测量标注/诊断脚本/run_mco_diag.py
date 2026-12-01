"""Buffered HSI/HSE clock comparison on PA8 / H2.5; never program Flash."""


def make_mco_config(cfgr, crh, source):
    if source not in ('HSI', 'HSE'):
        raise ValueError('Only reviewed HSI and HSE MCO sources are allowed')
    return (cfgr & ~0x07000000) | ({'HSI': 5, 'HSE': 6}[source] << 24), (crh & ~15) | 11


if __name__ == '__main__':
    import argparse
    import datetime
    import hashlib
    import json
    import queue
    import sys
    import threading
    import time
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--burst', choices=('HSI', 'HSE'), help='Output one source for 0.5s, then immediately restore')
    parser.add_argument('--pullup-step', action='store_true', help='PA8 weak pulldown to pullup step for 0.5s; no strong drive')
    parser.add_argument('--pa2-pulldown-step', action='store_true', help='PA2 analog input to weak pulldown for 0.5s; no strong drive')
    args = parser.parse_args()
    if sum((bool(args.burst), args.pullup_step, args.pa2_pulldown_step)) > 1:
        parser.error('Select only one burst/step mode')
    if not args.run:
        print('No hardware access. --run temporarily routes HSI then HSE to PA8 / H2.5, with bounded operator waits and verified reset recovery.')
        sys.exit(0)

    from run_adc_diag import Commander, IMAGE, BASE

    CR, CFGR, APB2EN = 0x40021000, 0x40021004, 0x40021018
    CRH, PB_ODR, DBG = 0x40010804, 0x40010c0c, 0xe0042004
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    report = {'stamp': stamp, 'test': 'HSI_HSE_buffered_MCO_PA8_H2_5',
              'operator_crystal_marking': 'YXC 8.000 6335X', 'stages': {},
              'transport_warnings': []}
    if args.pullup_step:
        report['test'] = 'PA8_H2_5_weak_pullup_step'
    if args.pa2_pulldown_step:
        report['test'] = 'PA2_R41_weak_pulldown_step'
    expected = IMAGE.read_bytes()
    assert hashlib.sha256(expected).hexdigest() == 'f67f21fbecf4808b4c8a3abae5eb8169ce17cbd322957f5053728c6eaa11232b'
    c = Commander(frequency=100000)
    modified = False
    dbg_before = None
    try:
        before = BASE / (stamp + '-mco-before.bin')
        c.command(f'savemem 0x08000000 {len(expected)} {before.as_posix()}', timeout=60)
        assert before.read_bytes() == expected, 'Wrong target image; no temporary writes allowed'
        assert c.read(PB_ODR) & 0x300 == 0, 'USB or charging enabled; review before diagnostic'
        dbg_before = c.read(DBG)
        modified = True
        c.write(DBG, dbg_before | 0x100)
        c.require_bits(DBG, 0x100, 0x100)
        c.command('halt')
        assert 'Halted' in c.command('status')
        c.write(CR, c.read(CR) | 1)
        c.require_bits(CR, 2, 2)
        c.write(CFGR, c.read(CFGR) & ~3)
        c.require_bits(CFGR, 12, 0)  # System runs on HSI for BOTH comparisons.
        c.write(CR, c.read(CR) & ~((1 << 24) | (1 << 19)))
        c.require_bits(CR, 1 << 25, 0)
        c.write(APB2EN, c.read(APB2EN) | 5)  # GPIOA + AFIO clocks.
        sources = ('PA2_PULLDOWN',) if args.pa2_pulldown_step else (('PULLUP',) if args.pullup_step else ((args.burst,) if args.burst else ('HSI', 'HSE')))
        for source in sources:
            if source == 'HSE':
                c.write(CR, c.read(CR) | (1 << 16))
                ready, value = c.wait_bits(CR, 1 << 17, 1 << 17)
                report['hse_ready_before_output'] = {'ready': ready, 'CR': value}
            if args.pa2_pulldown_step:
                new_cfgr = c.read(CFGR) & ~0x07000000
                new_crh = c.read(CRH)
                c.write(0x40010814, 1 << 2)
            elif args.pullup_step:
                new_cfgr = c.read(CFGR) & ~0x07000000
                new_crh = (c.read(CRH) & ~15) | 8
                c.write(0x40010814, 1 << 8)
            else:
                new_cfgr, new_crh = make_mco_config(c.read(CFGR), c.read(CRH), source)
            c.write(CRH, new_crh)
            c.write(CFGR, new_cfgr)
            c.require_bits(CFGR, 0x07000000, new_cfgr & 0x07000000)
            c.require_bits(CRH, 15, new_crh & 15)
            if args.pullup_step:
                time.sleep(0.05)
                report['IDR_before_pullup'] = c.read(0x40010808)
                c.write(0x40010810, 1 << 8)
                c.require_bits(0x4001080c, 1 << 8, 1 << 8)
            if args.pa2_pulldown_step:
                before_crl = c.read(0x40010800)
                assert before_crl & 0xf00 == 0, 'PA2 was not analog before the step'
                report['PA2_before_step'] = {'CRL': before_crl, 'IDR': c.read(0x40010808)}
                c.write(0x40010800, (before_crl & ~0xf00) | 0x800)
                c.require_bits(0x40010800, 0xf00, 0x800)
                c.require_bits(0x4001080c, 4, 0)
            if args.burst or args.pullup_step or args.pa2_pulldown_step:
                time.sleep(0.5)
                snapshot = {'status': c.command('status').strip(), 'CR': c.read(CR),
                            'CFGR': c.read(CFGR), 'CRH': c.read(CRH), 'DBG': c.read(DBG)}
                assert 'Halted' in snapshot['status']
                assert snapshot['CFGR'] & 0x07000000 == new_cfgr & 0x07000000
                assert snapshot['CRH'] & 15 == new_crh & 15
                assert snapshot['CFGR'] & 12 == 0
                assert snapshot['DBG'] & 0x100
                if args.pullup_step:
                    snapshot['IDR'] = c.read(0x40010808)
                    snapshot['ODR'] = c.read(0x4001080c)
                    assert snapshot['ODR'] & (1 << 8)
                if args.pa2_pulldown_step:
                    snapshot['CRL'] = c.read(0x40010800)
                    snapshot['IDR'] = c.read(0x40010808)
                    snapshot['ODR'] = c.read(0x4001080c)
                    assert snapshot['CRL'] & 0xf00 == 0x800
                    assert snapshot['ODR'] & 4 == 0
                mode = '0.5s_weak_pulldown' if args.pa2_pulldown_step else ('0.5s_weak_pullup' if args.pullup_step else '0.5s_burst')
                report['stages'][source] = {'mode': mode, 'last_state': snapshot}
                print('BURST_COMPLETE_' + source, flush=True)
                continue
            answers = queue.Queue()
            threading.Thread(target=lambda: answers.put(sys.stdin.readline().strip()), daemon=True).start()
            deadline = time.monotonic() + 600
            report['stages'][source] = {'verified_checks': 0}
            print('WAIT_SCOPE_' + source + ': press AUTO and report actual frequency/shape; input abort restores; timeout 600s.', flush=True)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Scope response timed out; restoring original program')
                try:
                    answer = answers.get(timeout=min(5, remaining))
                except queue.Empty:
                    answer = None
                for attempt in range(3):
                    try:
                        snapshot = {'status': c.command('status').strip(), 'CR': c.read(CR),
                                    'CFGR': c.read(CFGR), 'CRH': c.read(CRH), 'DBG': c.read(DBG)}
                        break
                    except RuntimeError as exc:
                        if 'AP wait' not in str(exc) or attempt == 2:
                            raise
                        report['transport_warnings'].append({'source': source, 'error': str(exc)})
                        time.sleep(0.1)
                assert 'Halted' in snapshot['status'], 'Target resumed/reset'
                assert snapshot['CRH'] & 15 == 11, 'PA8 mode lost'
                assert snapshot['CFGR'] & 0x07000000 == new_cfgr & 0x07000000, 'MCO source changed'
                assert snapshot['CFGR'] & 12 == 0, 'System no longer on HSI'
                assert snapshot['DBG'] & 0x100, 'Watchdog freeze lost'
                report['stages'][source]['verified_checks'] += 1
                report['stages'][source]['last_state'] = snapshot
                if answer is not None:
                    if answer.startswith('"'):
                        answer = json.loads(answer)
                    if not answer or answer.lower() in ('abort', 'quit', 'stop'):
                        raise RuntimeError('Operator aborted')
                    report['stages'][source]['operator_observation'] = answer
                    break
    except Exception as exc:
        report['error'] = repr(exc)
        raise
    finally:
        try:
            if modified:
                c.command('reset sysresetreq')
                c.command('sleep 500')
                if dbg_before is not None:
                    c.write(DBG, dbg_before)
                c.close()
                c2 = Commander(frequency=100000)
                try:
                    after = BASE / (stamp + '-mco-after.bin')
                    c2.command(f'savemem 0x08000000 {len(expected)} {after.as_posix()}', timeout=60)
                    actual = after.read_bytes()
                    report['restored'] = {'status': c2.command('status').strip(),
                                          'flash_unchanged': actual == expected,
                                          'sha256': hashlib.sha256(actual).hexdigest(),
                                          'CRH': c2.read(CRH), 'CRL': c2.read(0x40010800),
                                          'CFGR': c2.read(CFGR)}
                    assert actual == expected
                    assert 'Running' in report['restored']['status']
                    assert report['restored']['CFGR'] & 0x07000000 == 0
                    if args.pa2_pulldown_step:
                        assert report['restored']['CRL'] & 0xf00 != 0x800, 'Diagnostic PA2 pulldown was not cleared'
                finally:
                    report['restore_commands'] = c2.records
                    c2.close()
        finally:
            report['commands'] = c.records
            c.close()
            path = BASE / (stamp + '-mco-report.json')
            path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
            print(json.dumps({k: v for k, v in report.items() if 'commands' not in k}, indent=2, ensure_ascii=False), flush=True)
            print('REPORT', path, flush=True)
