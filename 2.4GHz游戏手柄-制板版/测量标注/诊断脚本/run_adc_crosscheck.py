"""Cross-check ADC1/ADC2 without DMA; restore the original application.
Run only after approval for temporary halted SWD diagnostics. No Flash writes.
"""
import datetime
import hashlib
import json
import statistics
from run_adc_diag import (
    BASE, IMAGE, Commander, RCC_CR, RCC_CFGR, RCC_APB2ENR, RCC_APB2RSTR,
    DBG_CR, GPIOA_CRL, GPIOB_BRR, GPIOB_ODR, DMA_CCR1,
    HSION, HSIRDY, HSEON, PLLON, PLLRDY,
)


def crosscheck(c, report):
    expected = IMAGE.read_bytes()
    pre = BASE / (report['stamp'] + '-cross-pre.bin')
    c.command(f'savemem 0x08000000 {len(expected)} {pre.as_posix()}')
    assert pre.read_bytes() == expected
    dbg_before = c.read(DBG_CR)
    assert c.read(GPIOB_ODR) & 0x300 == 0
    report['temporary_writes_started'] = True
    try:
        c.write(DBG_CR, dbg_before | 0x100)
        c.require_bits(DBG_CR, 0x100, 0x100)
        c.command('halt')
        assert 'Halted' in c.command('status')
        c.write(GPIOB_BRR, 0x300)
        c.write(DMA_CCR1, 0)
        c.write(0x40012408, 0)
        c.write(RCC_CR, c.read(RCC_CR) | HSION)
        c.require_bits(RCC_CR, HSIRDY, HSIRDY)
        c.write(RCC_CFGR, c.read(RCC_CFGR) & ~3)
        c.require_bits(RCC_CFGR, 0xc, 0)
        c.write(RCC_CR, c.read(RCC_CR) & ~(PLLON | HSEON | (1 << 19)))
        c.require_bits(RCC_CR, PLLRDY, 0)
        c.write(RCC_CFGR, 2 << 14)  # ADC clock = HSI8 /6.
        c.write(RCC_APB2ENR, c.read(RCC_APB2ENR) | (1 << 9) | (1 << 10) | 0xc)
        reset = c.read(RCC_APB2RSTR)
        c.write(RCC_APB2RSTR, reset | (3 << 9))
        c.write(RCC_APB2RSTR, reset & ~(3 << 9))
        c.write(GPIOA_CRL, c.read(GPIOA_CRL) & ~0xfffff)
        triggers = {}
        for base, label in ((0x40012400, 'ADC1'), (0x40012800, 'ADC2')):
            c.write(base + 0x04, 0)  # Independent, non-scan operation.
            c.write(base + 0x0c, 7 << 21 if label == 'ADC1' else 0)
            c.write(base + 0x10, 0x7fff)  # Channels 0..4 at 239.5 cycles.
            c.write(base + 0x2c, 0)
            c.write(base + 0x30, 0)
            c.write(base + 0x34, 2)
            on = 1 | ((1 << 23) if label == 'ADC1' else 0)
            c.write(base + 0x08, on)
            c.command('sleep 10')
            c.write(base + 0x08, on | 8)
            c.require_bits(base + 0x08, 8, 0)
            c.write(base + 0x08, on | 4)
            c.require_bits(base + 0x08, 4, 0)
            triggers[base] = on | (7 << 17) | (1 << 20)
            c.write(base + 0x08, triggers[base])

        def sample(base, channel):
            c.write(base + 0x34, channel)
            assert c.read(base + 0x34) == channel
            c.write(base, 0)
            c.write(base + 0x08, triggers[base] | (1 << 22))
            c.require_bits(base, 2, 2, timeout=0.5)
            value = c.read(base + 0x4c) & 0xffff
            assert value <= 4095
            return value

        report['clock'] = {'RCC_CR': c.read(RCC_CR), 'RCC_CFGR': c.read(RCC_CFGR)}
        report['vref_before'] = [sample(0x40012400, 17) for _ in range(5)]
        channels = {}
        for channel in (2, 0, 1, 3, 4):
            sample(0x40012400, channel)
            sample(0x40012800, channel)
            values = {'ADC1': [], 'ADC2': []}
            for _ in range(5):
                values['ADC1'].append(sample(0x40012400, channel))
                values['ADC2'].append(sample(0x40012800, channel))
            channels['PA' + str(channel)] = values
        report['external_channels'] = channels
        report['vref_after'] = [sample(0x40012400, 17) for _ in range(5)]
        report['expected_PA2_if_3_02V_and_VDDA_3_28V'] = round(3.02 / 3.28 * 4095)
        report['median_PA2'] = {key: statistics.median(values)
                                for key, values in channels['PA2'].items()}
    finally:
        report['restore_attempted'] = True
        c.command('reset sysresetreq')
        c.command('sleep 1000')
        status = c.command('status')
        if 'Halted' in status:
            c.command('continue')
            c.command('sleep 500')
            status = c.command('status')
        c.write(DBG_CR, dbg_before)
        post = BASE / (report['stamp'] + '-cross-post.bin')
        c.command(f'savemem 0x08000000 {len(expected)} {post.as_posix()}')
        after = post.read_bytes()
        report['restored'] = {
            'status': status.strip(), 'flash_unchanged': after == expected,
            'sha256': hashlib.sha256(after).hexdigest(), 'rcc_cr': c.read(RCC_CR),
            'rcc_cfgr': c.read(RCC_CFGR), 'GPIOB_ODR': c.read(GPIOB_ODR),
        }
        assert after == expected
        assert 'Running' in status


def main():
    report = {'stamp': datetime.datetime.now().strftime('%Y%m%d-%H%M%S'), 'test': 'ADC1_ADC2_crosscheck'}
    c = Commander()
    try:
        report['initial_status'] = c.command('status').strip()
        crosscheck(c, report)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        report['commands'] = c.records
        (BASE / (report['stamp'] + '-cross-report.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
        try:
            c.close()
        finally:
            print(json.dumps({k: v for k, v in report.items() if k != 'commands'}, indent=2))


if __name__ == '__main__':
    main()
