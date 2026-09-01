#ifndef FLOW_RING_BOARD_IO_H_
#define FLOW_RING_BOARD_IO_H_

#include <stdbool.h>
#include <stdint.h>

struct board_io_stats {
	bool button_pressed;
	uint32_t press_count;
	uint32_t release_count;
};

typedef void (*board_io_touch_handler_t)(bool pressed);

int board_io_init(void);
void board_io_set_touch_handler(board_io_touch_handler_t handler);
void board_io_led_set(bool enabled);
void board_io_led_pulse(uint32_t duration_ms);
void board_io_get_stats(struct board_io_stats *stats);
uint32_t board_io_last_release_cycle(void);

#endif /* FLOW_RING_BOARD_IO_H_ */
