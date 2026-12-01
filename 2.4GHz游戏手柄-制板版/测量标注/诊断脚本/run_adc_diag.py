"""Temporary, non-Flash STM32F103 ADC/PLL diagnosis via a single CLI session.
Default: read-only inspection. --run requires explicit user approval beforehand.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
EXE = 'C:/Users/mizuiroh/.vscode/extensions/arm.vscode-cmsis-debugger-1.10.1-win32-x64/tools/pyocd/pyocd.exe'
PACK = 'C:/Users/mizuiroh/AppData/Local/Arm/Packs/.Download/Keil.STM32F1xx_DFP.2.4.1.pack'
IMAGE = Path('E:/GitHub/MZIR-s-odd-ideas/Embedded-YueQian/Sect-3/Project3/2.4GHz游戏手柄-制板版/固件/gamepad/build/r4_gamepad.bin')
RCC_CR = 0x40021000
RCC_CFGR = 0x40021004
RCC_APB2RSTR = 0x4002100c
RCC_APB2ENR = 0x40021018
DBG_CR = 0xe0042004
ADC_SR = 0x40012400
ADC_CR1 = 0x40012404
ADC_CR2 = 0x40012408
ADC_SMPR1 = 0x4001240c
ADC_SMPR2 = 0x40012410
ADC_SQR1 = 0x4001242c
ADC_SQR2 = 0x40012430
ADC_SQR3 = 0x40012434
ADC_DR = 0x4001244c
DMA_CCR1 = 0x40020008
GPIOA_CRL = 0x40010800
GPIOB_BRR = 0x40010c14
GPIOB_ODR = 0x40010c0c
HSION = 1
HSIRDY = 1 << 1
HSEON = 1 << 16
HSERDY = 1 << 17
PLLON = 1 << 24
PLLRDY = 1 << 25


class Commander:
    def __init__(self, frequency=1000000):
        self.records = []
        self.serial = 0
        self.q = queue.Queue()
        self.p = subprocess.Popen([
            EXE, 'commander', '--no-config', '--no-wait', '--target', 'stm32f103c8',
            '--pack', PACK, '--frequency', str(frequency), '--connect', 'attach',
            '-O', 'auto_unlock=false', '-O', 'resume_on_disconnect=false',
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1)
        def read_output():
            assert self.p.stdout is not None
            for line in self.p.stdout:
                self.q.put(line)
            self.q.put(None)
        threading.Thread(target=read_output, daemon=True).start()

    def command(self, command, timeout=15):
        self.serial += 1
        marker = f'__R4_DIAG_ACK_{self.serial:04d}__'
        assert self.p.stdin is not None
        self.p.stdin.write(command + '\n' + '$print("' + marker + '")\n')
        self.p.stdin.flush()
        lines = []
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(command)
            line = self.q.get(timeout=remaining)
            if line is None:
                raise RuntimeError(f'CLI exited during {command}: ' + ''.join(lines))
            if marker in line:
                break
            lines.append(line)
        output = ''.join(lines)
        self.records.append({'command': command, 'output': output})
        if re.search(r'(^|\n)(?:pyocd>\s*)?(?:Error:|Traceback|[0-9]+ E )', output):
            raise RuntimeError(output)
        return output

    def read(self, address):
        output = self.command(f'read32 0x{address:08x} 4')
        match = re.search(rf'{address:08x}:\s+([0-9a-f]{{8}})', output, re.I)
        if not match:
            raise RuntimeError('No register value: ' + output)
        return int(match[1], 16)

    def write(self, address, value):
        self.command(f'write32 0x{address:08x} 0x{value:08x}')

    def wait_bits(self, address, mask, expected, timeout=1):
        deadline = time.monotonic() + timeout
        while True:
            value = self.read(address)
            if value & mask == expected:
                return True, value
            if time.monotonic() >= deadline:
                return False, value
            time.sleep(0.005)

    def require_bits(self, address, mask, expected, timeout=1):
        ok, value = self.wait_bits(address, mask, expected, timeout)
        if not ok:
            raise RuntimeError(f'Bits did not settle at {address:#x}: {value:#x}')
        return value

    def close(self):
        if self.p.poll() is None:
            assert self.p.stdin is not None
            self.p.stdin.write('quit\n')
            self.p.stdin.flush()
            self.p.wait(timeout=10)


def run_diagnosis(c, report, use_internal_pll=False):
    expected = IMAGE.read_bytes()
    snapshot = BASE / (report['stamp'] + '-flash-before.bin')
    c.command(f'savemem 0x08000000 {len(expected)} {snapshot.as_posix()}')
    assert snapshot.read_bytes() == expected, 'Installed image differs; stop before writes'
    before = {name: c.read(address) for name, address in {
        'rcc_cr': RCC_CR, 'rcc_cfgr': RCC_CFGR, 'dbg_cr': DBG_CR,
        'gpio_b_odr': GPIOB_ODR, 'adc_cr1': ADC_CR1, 'adc_cr2': ADC_CR2,
        'dma_ccr1': DMA_CCR1,
    }.items()}
    report['before'] = before
    assert before['gpio_b_odr'] & 0x300 == 0, 'USB/charging was enabled; review before diagnostic'
    report['temporary_writes_started'] = True
    try:
        # Freeze the running application's watchdog before halting. The DFP's
        # DebugCoreStart resets DBGMCU_CR, so do not reconnect mid-diagnostic.
        c.write(DBG_CR, before['dbg_cr'] | (1 << 8))
        c.require_bits(DBG_CR, 1 << 8, 1 << 8)
        c.command('halt')
        assert 'Halted' in c.command('status')
        c.write(GPIOB_BRR, 0x300)  # Never force USB attach or charge enable.
        assert c.read(GPIOB_ODR) & 0x300 == 0
        c.write(DMA_CCR1, 0)
        c.write(ADC_CR2, 0)

        c.write(RCC_CR, c.read(RCC_CR) | HSION)
        c.require_bits(RCC_CR, HSIRDY, HSIRDY)
        c.write(RCC_CFGR, c.read(RCC_CFGR) & ~3)
        c.require_bits(RCC_CFGR, 3 << 2, 0)  # SWS=HSI before disabling PLL.
        c.write(RCC_CR, c.read(RCC_CR) & ~(PLLON | HSEON | (1 << 19)))
        c.require_bits(RCC_CR, PLLRDY, 0)
        c.write(RCC_CFGR, 2 << 14)  # HSI SYSCLK, APB2 /1, ADC /6.
        if use_internal_pll:
            # HSI/2 * 9 = nominal 36MHz; ADC /6 = 6MHz. No HSE needed.
            # The application has already configured Flash for up to 72MHz.
            c.write(RCC_CFGR, (2 << 14) | (7 << 18))
            c.write(RCC_CR, c.read(RCC_CR) | PLLON)
            c.require_bits(RCC_CR, PLLRDY, PLLRDY)
            c.write(RCC_CFGR, c.read(RCC_CFGR) | 2)
            c.require_bits(RCC_CFGR, 3 << 2, 2 << 2)
            c.command('sleep 100')
            c.require_bits(RCC_CR, PLLRDY, PLLRDY)
        clock_key = 'hsi_pll_clock' if use_internal_pll else 'hsi_clock'
        report[clock_key] = {'cr': c.read(RCC_CR), 'cfgr': c.read(RCC_CFGR)}

        c.write(RCC_APB2ENR, c.read(RCC_APB2ENR) | (1 << 9) | (1 << 2) | (1 << 3))
        reset_before = c.read(RCC_APB2RSTR)
        c.write(RCC_APB2RSTR, reset_before | (1 << 9))
        c.write(RCC_APB2RSTR, reset_before & ~(1 << 9))
        c.write(GPIOA_CRL, c.read(GPIOA_CRL) & ~(0xf << 8))  # PA2 analog.
        c.write(ADC_CR1, 0)  # No scan, no injected/dual mode.
        c.write(ADC_SMPR1, 7 << 21)  # VREFINT channel 17, 239.5 cycles.
        c.write(ADC_SMPR2, 7 << 6)   # PA2 channel 2, 239.5 cycles.
        c.write(ADC_SQR1, 0)
        c.write(ADC_SQR2, 0)
        c.write(ADC_SQR3, 2)
        adc_on = 1 | (1 << 23)
        c.write(ADC_CR2, adc_on)
        c.command('sleep 10')
        c.write(ADC_CR2, adc_on | (1 << 3))
        c.require_bits(ADC_CR2, 1 << 3, 0)
        c.write(ADC_CR2, adc_on | (1 << 2))
        c.require_bits(ADC_CR2, 1 << 2, 0)
        adc_trigger = adc_on | (7 << 17) | (1 << 20)
        c.write(ADC_CR2, adc_trigger)

        def sample(channel):
            c.write(ADC_SQR3, channel)
            c.write(ADC_SR, 0)
            c.write(ADC_CR2, adc_trigger | (1 << 22))
            c.require_bits(ADC_SR, 1 << 1, 1 << 1, timeout=0.5)
            value = c.read(ADC_DR) & 0xffff  # Intentional consume of ADC result.
            assert 0 <= value <= 4095
            return value

        results = {}
        for channel, label in ((2, 'PA2'), (17, 'VREFINT')):
            sample(channel)  # Discard first conversion after channel change.
            results[label] = [sample(channel) for _ in range(5)]
        result_key = 'single_channel_adc_hsi_pll_no_dma' if use_internal_pll else 'single_channel_adc_hsi_no_dma'
        report[result_key] = results

        if use_internal_pll:
            c.write(RCC_CFGR, c.read(RCC_CFGR) & ~3)
            c.require_bits(RCC_CFGR, 3 << 2, 0)

        # Keep SYSCLK on HSI throughout both PLL source tests.
        pll_tests = []
        for external in (False, True):
            c.write(RCC_CR, c.read(RCC_CR) & ~PLLON)
            c.require_bits(RCC_CR, PLLRDY, 0)
            if external:
                c.write(RCC_CR, c.read(RCC_CR) | HSEON)
                hse_ready, value = c.wait_bits(RCC_CR, HSERDY, HSERDY, timeout=1)
                if not hse_ready:
                    pll_tests.append({'source': 'HSE', 'hse_ready': False, 'pll_ready': False, 'cr': value})
                    continue
            cfgr = (2 << 14) | (7 << 18) | ((1 << 16) if external else 0)
            c.write(RCC_CFGR, cfgr)
            assert c.read(RCC_CFGR) & (3 << 2) == 0
            c.write(RCC_CR, c.read(RCC_CR) | PLLON)
            ready, value = c.wait_bits(RCC_CR, PLLRDY, PLLRDY, timeout=0.25)
            pll_tests.append({'source': 'HSE' if external else 'HSI/2',
                              'pll_ready': ready, 'cr': value, 'cfgr': c.read(RCC_CFGR)})
        report['pll_tests_while_sysclk_hsi'] = pll_tests
    finally:
        report['restore_attempted'] = True
        try:
            c.command('reset sysresetreq')
            c.command('sleep 500')
            status = c.command('status')
            if 'Halted' in status:
                c.command('continue')
                c.command('sleep 500')
                status = c.command('status')
            c.write(DBG_CR, before['dbg_cr'])
            readback = BASE / (report['stamp'] + '-flash-after.bin')
            c.command(f'savemem 0x08000000 {len(expected)} {readback.as_posix()}')
            after = readback.read_bytes()
            report['after_restore'] = {
                'status': status.strip(), 'flash_unchanged': after == expected,
                'flash_sha256': hashlib.sha256(after).hexdigest(),
                'rcc_cr': c.read(RCC_CR), 'rcc_cfgr': c.read(RCC_CFGR),
                'dbg_cr': c.read(DBG_CR), 'gpio_b_odr': c.read(GPIOB_ODR),
                'ms_ticks': c.read(0x2000010c),
            }
            c.command('sleep 1000')
            report['after_restore']['ms_ticks_later'] = c.read(0x2000010c)
            report['after_restore']['rcc_cr_later'] = c.read(RCC_CR)
            assert after == expected
            assert 'Running' in status
        except Exception as error:
            report['restore_error'] = repr(error)
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
    report = {'stamp': datetime.datetime.now().strftime('%Y%m%d-%H%M%S'), 'mode': 'diagnostic' if args.run else 'read-only'}
    c = Commander()
    try:
        report['initial_status'] = c.command('status').strip()
        report['initial_cr'] = c.read(RCC_CR)
        report['initial_dbg_cr'] = c.read(DBG_CR)
        if args.run:
            run_diagnosis(c, report)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        report['commands'] = c.records
        (BASE / (report['stamp'] + '-report.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        try:
            c.close()
        finally:
            print(json.dumps({k: v for k, v in report.items() if k != 'commands'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
