#ifndef FLOW_RING_BATTERY_MONITOR_H_
#define FLOW_RING_BATTERY_MONITOR_H_

#include <stdint.h>

struct battery_reading {
	int16_t raw;
	int32_t divider_mv;
	int32_t battery_mv;
};

struct battery_monitor_stats {
	uint32_t read_count;
	uint32_t read_failures;
	struct battery_reading latest;
};

int battery_monitor_init(void);
int battery_monitor_read(struct battery_reading *reading);
void battery_monitor_get_stats(struct battery_monitor_stats *stats);
uint8_t battery_monitor_percent(int32_t battery_mv);

#endif /* FLOW_RING_BATTERY_MONITOR_H_ */
