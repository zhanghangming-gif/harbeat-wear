#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>

#define IMU_POWER_NODE DT_NODELABEL(pdm_imu_pwr)
#define IMU_POWER_CYCLE_PRIORITY 80

static const struct gpio_dt_spec imu_power =
	GPIO_DT_SPEC_GET(IMU_POWER_NODE, enable_gpios);

static int gate2_imu_power_cycle(void)
{
	int err;

	if (!gpio_is_ready_dt(&imu_power)) {
		return -ENODEV;
	}

	err = gpio_pin_configure_dt(&imu_power, GPIO_OUTPUT_INACTIVE);
	if (err != 0) {
		return err;
	}

	k_busy_wait(100000);
	err = gpio_pin_set_dt(&imu_power, 1);
	if (err != 0) {
		return err;
	}
	k_busy_wait(10000);

	return 0;
}

/* Run after GPIO/regulator init (41/45), before the IMU sensor init (90). */
SYS_INIT(gate2_imu_power_cycle, POST_KERNEL, IMU_POWER_CYCLE_PRIORITY);
