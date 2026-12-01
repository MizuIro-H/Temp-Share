/* nRF24L01+ 驱动：软件 SPI，引脚由各工程 board.h 的 NRF_* 宏给出 */
#ifndef NRF24_H
#define NRF24_H
#include <stdint.h>

int  nrf24_probe(void);                 /* 配置引脚并探测模块，1 = 检测到 */

/* 配置为发送端（PTX）或接收端（PRX）。addr 5 字节，payload 为静态载荷长度。 */
void nrf24_init_tx(uint8_t channel, const uint8_t *addr, uint8_t payload);
void nrf24_init_rx(uint8_t channel, const uint8_t *addr, uint8_t payload);

/* 发送端：非阻塞。tx_busy 返回 0=空闲可发 1=发送中；上一包是否收到应答用 tx_last_ok 取。 */
int  nrf24_tx_busy(void);
void nrf24_tx_start(const uint8_t *buf);
int  nrf24_tx_last_ok(void);            /* 上一包是否收到应答 */

/* 接收端：有包则读出返回 1 */
int  nrf24_rx_read(uint8_t *buf);

void nrf24_power_down(void);

/* 健康检查：模块掉电复位（电池跌落、杜邦线接触不良）会丢失全部配置。
 * 读 CONFIG 与初始化值比较，不一致则按上次参数重新初始化，返回 0；正常返回 1。
 * 建议每 0.5s 调用一次。 */
int  nrf24_check(void);
uint32_t nrf24_reinit_count(void);

#endif
