#ifndef FLOW_RING_APP_CONTROLLER_H_
#define FLOW_RING_APP_CONTROLLER_H_

#include <zephyr/kernel.h>

#include <flow_ring/app_state.h>

int app_controller_init(void);
void app_controller_process(k_timeout_t timeout);
enum app_state_id app_controller_state(void);

#endif /* FLOW_RING_APP_CONTROLLER_H_ */
