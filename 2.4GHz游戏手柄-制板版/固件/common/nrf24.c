/* nRF24L01+ 软件 SPI（模式 0）驱动。 */
#include "nrf24.h"
#include "board.h"

enum {
    R_CONFIG = 0x00, R_EN_AA = 0x01, R_EN_RXADDR = 0x02, R_SETUP_AW = 0x03, R_SETUP_RETR = 0x04,
    R_RF_CH = 0x05, R_RF_SETUP = 0x06, R_STATUS = 0x07, R_RX_ADDR_P0 = 0x0A, R_TX_ADDR = 0x10,
    R_RX_PW_P0 = 0x11, R_FIFO_STATUS = 0x17, R_DYNPD = 0x1C, R_FEATURE = 0x1D,
};
enum { C_W_REG = 0x20, C_R_RX = 0x61, C_W_TX = 0xA0, C_FLUSH_TX = 0xE1, C_FLUSH_RX = 0xE2, C_NOP = 0xFF };
enum { ST_RX_DR = 1u << 6, ST_TX_DS = 1u << 5, ST_MAX_RT = 1u << 4 };

static uint8_t pl_len;
static uint8_t tx_inflight, tx_ok;
static uint8_t tx_polls;                                  /* 发送中轮询次数，防止模块复位后永远"忙" */
static uint8_t cfg_mode;                                  /* 0 未初始化，0x0E 发送，0x0F 接收 */
static uint8_t cfg_ch, cfg_addr[5];
static uint32_t reinit_cnt;

static void spi_delay(void) { for (volatile int i = 0; i < 4; i++) {} }

static uint8_t spi_xfer(uint8_t out)
{
    uint8_t in = 0;
    for (int i = 7; i >= 0; i--) {
        pin_write(NRF_MOSI_PORT, NRF_MOSI_PIN, (out >> i) & 1);
        spi_delay();
        pin_set(NRF_SCK_PORT, NRF_SCK_PIN);
        spi_delay();
        in = (uint8_t)((in << 1) | pin_read(NRF_MISO_PORT, NRF_MISO_PIN));
        pin_clr(NRF_SCK_PORT, NRF_SCK_PIN);
    }
    return in;
}

static void csn(int v) { pin_write(NRF_CSN_PORT, NRF_CSN_PIN, v); }
static void ce(int v)  { pin_write(NRF_CE_PORT, NRF_CE_PIN, v); }

static uint8_t cmd(uint8_t c) { csn(0); uint8_t s = spi_xfer(c); csn(1); return s; }

static uint8_t reg_read(uint8_t r)
{
    csn(0); spi_xfer(r & 0x1F); uint8_t v = spi_xfer(C_NOP); csn(1);
    return v;
}
static void reg_write(uint8_t r, uint8_t v)
{
    csn(0); spi_xfer(C_W_REG | (r & 0x1F)); spi_xfer(v); csn(1);
}
static void buf_write(uint8_t c, const uint8_t *b, uint8_t n)
{
    csn(0); spi_xfer(c); for (uint8_t i = 0; i < n; i++) spi_xfer(b[i]); csn(1);
}

static void wait_us(uint32_t us) { for (volatile uint32_t i = 0; i < us * 12u; i++) {} }  /* 72MHz 下粗略 */

int nrf24_probe(void)
{
    csn(1); ce(0);
    pin_clr(NRF_SCK_PORT, NRF_SCK_PIN);
    pin_mode(NRF_CSN_PORT, NRF_CSN_PIN, PIN_OUT_2M);
    pin_mode(NRF_CE_PORT, NRF_CE_PIN, PIN_OUT_2M);
    pin_mode(NRF_SCK_PORT, NRF_SCK_PIN, PIN_OUT_2M);
    pin_mode(NRF_MOSI_PORT, NRF_MOSI_PIN, PIN_OUT_2M);
    pin_clr(NRF_MISO_PORT, NRF_MISO_PIN);                 /* 下拉：未插模块时读到 0 */
    pin_mode(NRF_MISO_PORT, NRF_MISO_PIN, PIN_IN_PULL);
    pin_set(NRF_IRQ_PORT, NRF_IRQ_PIN);                   /* IRQ 低有效，上拉；本驱动轮询 STATUS，不依赖它 */
    pin_mode(NRF_IRQ_PORT, NRF_IRQ_PIN, PIN_IN_PULL);
    wait_us(11000);                                       /* 上电复位 10.3ms */

    reg_write(R_SETUP_AW, 0x01);
    uint8_t a = reg_read(R_SETUP_AW);
    reg_write(R_SETUP_AW, 0x02);
    uint8_t b = reg_read(R_SETUP_AW);
    reg_write(R_SETUP_AW, 0x03);
    return a == 0x01 && b == 0x02;
}

static void common_init(uint8_t channel, const uint8_t *addr, uint8_t payload)
{
    ce(0);
    pl_len = payload;
    cfg_ch = channel;
    for (int i = 0; i < 5; i++) cfg_addr[i] = addr[i];
    reg_write(R_CONFIG, 0x0C);                            /* CRC 2 字节，掉电 */
    reg_write(R_SETUP_AW, 0x03);                          /* 5 字节地址 */
    reg_write(R_SETUP_RETR, (1u << 4) | 3u);              /* 重发间隔 500us（2Mbps+ACK 载荷富余），最多 3 次 */
    reg_write(R_RF_CH, channel & 0x7F);
    reg_write(R_RF_SETUP, 0x0E);                          /* 2Mbps，0dBm */
    reg_write(R_DYNPD, 0);
    reg_write(R_FEATURE, 0);
    reg_write(R_EN_AA, 0x01);                             /* 管道 0 自动应答 */
    reg_write(R_EN_RXADDR, 0x01);
    reg_write(R_RX_PW_P0, payload);
    buf_write(C_W_REG | R_RX_ADDR_P0, addr, 5);
    buf_write(C_W_REG | R_TX_ADDR, addr, 5);              /* PTX 收 ACK 需 P0 地址 = TX 地址 */
    cmd(C_FLUSH_TX);
    cmd(C_FLUSH_RX);
    reg_write(R_STATUS, ST_RX_DR | ST_TX_DS | ST_MAX_RT);
}

void nrf24_init_tx(uint8_t channel, const uint8_t *addr, uint8_t payload)
{
    common_init(channel, addr, payload);
    reg_write(R_CONFIG, 0x0E);                            /* PWR_UP，PRIM_RX=0 */
    wait_us(1600);                                        /* Tpd2stby 1.5ms */
    tx_inflight = 0;
    cfg_mode = 0x0E;
}

void nrf24_init_rx(uint8_t channel, const uint8_t *addr, uint8_t payload)
{
    common_init(channel, addr, payload);
    reg_write(R_CONFIG, 0x0F);                            /* PWR_UP，PRIM_RX=1 */
    wait_us(1600);
    ce(1);                                                /* 常开接收 */
    cfg_mode = 0x0F;
}

int nrf24_tx_busy(void)
{
    if (!tx_inflight) return 0;
    uint8_t st = cmd(C_NOP);
    if (st & ST_TX_DS)       { tx_ok = 1; }
    else if (st & ST_MAX_RT) { tx_ok = 0; cmd(C_FLUSH_TX); }
    else if (++tx_polls < 20) return 1;                   /* 正常 <3ms 内必有结果 */
    else { tx_ok = 0; cmd(C_FLUSH_TX); }                  /* 超时：当作失败，交给 nrf24_check 处理 */
    reg_write(R_STATUS, ST_TX_DS | ST_MAX_RT);
    tx_inflight = 0;
    return 0;
}

void nrf24_tx_start(const uint8_t *buf)
{
    buf_write(C_W_TX, buf, pl_len);
    ce(1);
    wait_us(1000);
    ce(0);
    tx_inflight = 1;
    tx_polls = 0;
}

int nrf24_tx_last_ok(void) { return tx_ok; }

int nrf24_rx_read(uint8_t *buf)
{
    if (reg_read(R_FIFO_STATUS) & 0x01) return 0;         /* RX_EMPTY */
    csn(0);
    spi_xfer(C_R_RX);
    for (uint8_t i = 0; i < pl_len; i++) buf[i] = spi_xfer(C_NOP);
    csn(1);
    reg_write(R_STATUS, ST_RX_DR);
    return 1;
}

void nrf24_power_down(void)
{
    ce(0);
    reg_write(R_CONFIG, 0x0C);
    cfg_mode = 0;
}

int nrf24_check(void)
{
    if (!cfg_mode) return 1;
    if (reg_read(R_CONFIG) == cfg_mode && reg_read(R_RF_CH) == cfg_ch) return 1;
    reinit_cnt++;
    uint8_t a[5];
    for (int i = 0; i < 5; i++) a[i] = cfg_addr[i];
    if (cfg_mode == 0x0F) nrf24_init_rx(cfg_ch, a, pl_len);
    else nrf24_init_tx(cfg_ch, a, pl_len);
    return 0;
}

uint32_t nrf24_reinit_count(void) { return reinit_cnt; }
