#include <errno.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#define USER_NODE DT_PATH(zephyr_user)

#define IMU_ADDR_EXPECTED 0x6a
#define IMU_ADDR_ALT      0x6b

#define LSM6DS3_REG_INT1_CTRL  0x0d
#define LSM6DS3_REG_WHO_AM_I   0x0f
#define LSM6DS3_REG_CTRL1_XL   0x10
#define LSM6DS3_REG_CTRL2_G    0x11
#define LSM6DS3_REG_CTRL3_C    0x12
#define LSM6DS3_REG_OUT_TEMP_L 0x20

/* ST LSM6DS3TR-C datasheet: WHO_AM_I (0x0F) is fixed at 0x6A. */
#define LSM6DS3TR_C_WHO_AM_I 0x6a

#define PASS_CPU_RAM      BIT(0)
#define PASS_DEVICE_ID    BIT(1)
#define PASS_KERNEL_TIMER BIT(2)
#define PASS_GPIO_SETUP   BIT(3)
#define PASS_I2C_READY    BIT(4)
#define PASS_IMU_ID       BIT(5)
#define PASS_IMU_CONFIG   BIT(6)
#define PASS_IMU_SAMPLE   BIT(7)
#define PASS_TOUCH_INPUT  BIT(8)

#define FAIL_CPU_RAM      BIT(0)
#define FAIL_DEVICE_ID    BIT(1)
#define FAIL_KERNEL_TIMER BIT(2)
#define FAIL_GPIO_SETUP   BIT(3)
#define FAIL_I2C_READY    BIT(4)
#define FAIL_IMU_NO_ACK   BIT(5)
#define FAIL_IMU_BAD_ID   BIT(6)
#define FAIL_IMU_CONFIG   BIT(7)
#define FAIL_IMU_READ     BIT(8)
#define FAIL_IMU_ADDRESS  BIT(9)

/*
 * This symbol is intentionally global and volatile. If RTT is unavailable,
 * a debugger can find "flowring_status" in zephyr.elf and inspect it in RAM.
 */
struct flowring_bringup_status {
	uint32_t magic;
	uint32_t pass_bits;
	uint32_t fail_bits;
	int32_t last_error;
	uint32_t loop_count;
	uint8_t imu_address;
	uint8_t imu_who_am_i;
	uint8_t touch_level;
	uint8_t imu_int1_level;
	int16_t temperature_raw;
	int16_t gyro[3];
	int16_t accel[3];
};

volatile struct flowring_bringup_status flowring_status
	__attribute__((used));

static const struct device *const imu_i2c = DEVICE_DT_GET(DT_NODELABEL(imu_i2c));
static const struct gpio_dt_spec imu_int =
	GPIO_DT_SPEC_GET(USER_NODE, imu_int_gpios);
static const struct gpio_dt_spec touch_out =
	GPIO_DT_SPEC_GET(USER_NODE, touch_gpios);

static uint8_t imu_addr;
static bool imu_ready;

static void mark_pass(uint32_t bit, const char *name)
{
	flowring_status.pass_bits |= bit;
	printk("[PASS] %s\n", name);
}

static void mark_fail(uint32_t bit, const char *name, int err)
{
	flowring_status.fail_bits |= bit;
	flowring_status.last_error = err;
	printk("[FAIL] %s (error %d)\n", name, err);
}

static int test_cpu_and_ram(void)
{
	static uint32_t scratch[64];

	for (size_t i = 0; i < ARRAY_SIZE(scratch); ++i) {
		scratch[i] = 0xa5a50000u ^ (uint32_t)i;
	}

	for (size_t i = 0; i < ARRAY_SIZE(scratch); ++i) {
		if (scratch[i] != (0xa5a50000u ^ (uint32_t)i)) {
			return -EIO;
		}
	}

	memset(scratch, 0, sizeof(scratch));
	return 0;
}

static int print_device_id(void)
{
	uint8_t id[16];
	ssize_t length = hwinfo_get_device_id(id, sizeof(id));

	if (length <= 0) {
		return (length < 0) ? (int)length : -EIO;
	}

	printk("[PASS] nRF54L15 device ID: ");
	for (ssize_t i = 0; i < length; ++i) {
		printk("%02x", id[i]);
	}
	printk("\n");
	flowring_status.pass_bits |= PASS_DEVICE_ID;
	return 0;
}

static int configure_gpio_inputs(void)
{
	int err;

	if (!gpio_is_ready_dt(&imu_int) || !gpio_is_ready_dt(&touch_out)) {
		return -ENODEV;
	}

	err = gpio_pin_configure_dt(&imu_int, GPIO_INPUT);
	if (err != 0) {
		return err;
	}

	return gpio_pin_configure_dt(&touch_out, GPIO_INPUT);
}

static int imu_read_who_am_i(uint8_t address, uint8_t *value)
{
	return i2c_reg_read_byte(imu_i2c, address,
				 LSM6DS3_REG_WHO_AM_I, value);
}

static int imu_detect_and_configure(void)
{
	uint8_t who_am_i = 0;
	int err;

	if (!device_is_ready(imu_i2c)) {
		mark_fail(FAIL_I2C_READY, "GPIO I2C controller", -ENODEV);
		return -ENODEV;
	}
	mark_pass(PASS_I2C_READY, "GPIO I2C controller");

	err = imu_read_who_am_i(IMU_ADDR_EXPECTED, &who_am_i);
	if (err == 0) {
		imu_addr = IMU_ADDR_EXPECTED;
	} else {
		err = imu_read_who_am_i(IMU_ADDR_ALT, &who_am_i);
		if (err != 0) {
			mark_fail(FAIL_IMU_NO_ACK,
				  "LSM6DS3TR-C ACK at 0x6A/0x6B", err);
			return err;
		}
		imu_addr = IMU_ADDR_ALT;
		flowring_status.fail_bits |= FAIL_IMU_ADDRESS;
		printk("[WARN] IMU answered at 0x6B; PCB expects SA0=0 and 0x6A.\n");
	}

	flowring_status.imu_address = imu_addr;
	flowring_status.imu_who_am_i = who_am_i;
	printk("       IMU address=0x%02x WHO_AM_I=0x%02x\n",
	       imu_addr, who_am_i);

	if (who_am_i != LSM6DS3TR_C_WHO_AM_I) {
		mark_fail(FAIL_IMU_BAD_ID, "LSM6DS3TR-C WHO_AM_I", -ENODEV);
		return -ENODEV;
	}
	mark_pass(PASS_IMU_ID, "LSM6DS3TR-C WHO_AM_I=0x6A");

	/* BDU=1 and register auto-increment=1. */
	err = i2c_reg_write_byte(imu_i2c, imu_addr,
				 LSM6DS3_REG_CTRL3_C, 0x44);
	if (err != 0) {
		goto configure_failed;
	}

	/* Accelerometer: 104 Hz, +/-2 g. */
	err = i2c_reg_write_byte(imu_i2c, imu_addr,
				 LSM6DS3_REG_CTRL1_XL, 0x40);
	if (err != 0) {
		goto configure_failed;
	}

	/* Gyroscope: 104 Hz, 245 dps. */
	err = i2c_reg_write_byte(imu_i2c, imu_addr,
				 LSM6DS3_REG_CTRL2_G, 0x40);
	if (err != 0) {
		goto configure_failed;
	}

	/* Route accelerometer and gyroscope data-ready signals to INT1. */
	err = i2c_reg_write_byte(imu_i2c, imu_addr,
				 LSM6DS3_REG_INT1_CTRL, 0x03);
	if (err != 0) {
		goto configure_failed;
	}

	k_sleep(K_MSEC(120));
	mark_pass(PASS_IMU_CONFIG, "LSM6DS3TR-C configuration");
	return 0;

configure_failed:
	mark_fail(FAIL_IMU_CONFIG, "LSM6DS3TR-C configuration", err);
	return err;
}

static int imu_read_sample(void)
{
	uint8_t raw[14];
	int err = i2c_burst_read(imu_i2c, imu_addr,
				 LSM6DS3_REG_OUT_TEMP_L, raw, sizeof(raw));

	if (err != 0) {
		return err;
	}

	flowring_status.temperature_raw = (int16_t)sys_get_le16(&raw[0]);
	flowring_status.gyro[0] = (int16_t)sys_get_le16(&raw[2]);
	flowring_status.gyro[1] = (int16_t)sys_get_le16(&raw[4]);
	flowring_status.gyro[2] = (int16_t)sys_get_le16(&raw[6]);
	flowring_status.accel[0] = (int16_t)sys_get_le16(&raw[8]);
	flowring_status.accel[1] = (int16_t)sys_get_le16(&raw[10]);
	flowring_status.accel[2] = (int16_t)sys_get_le16(&raw[12]);
	flowring_status.pass_bits |= PASS_IMU_SAMPLE;

	printk("IMU A[%6d %6d %6d] G[%6d %6d %6d]",
	       flowring_status.accel[0], flowring_status.accel[1],
	       flowring_status.accel[2], flowring_status.gyro[0],
	       flowring_status.gyro[1], flowring_status.gyro[2]);
	return 0;
}

int main(void)
{
	int err;
	int previous_touch = -1;

	memset((void *)&flowring_status, 0, sizeof(flowring_status));
	flowring_status.magic = 0x46524e47u; /* ASCII "FRNG" */

	printk("\n\n========================================\n");
	printk("Flow Ring SAFE bring-up - nRF54L15 QFAA\n");
	printk("NO BLE / NO RADIO / NO ADC / NO CHARGER TEST\n");
	printk("Power: external 3.0 V on TP9, GND on TP10\n");
	printk("Console: RTT over SWD\n");
	printk("========================================\n");

	err = test_cpu_and_ram();
	if (err == 0) {
		mark_pass(PASS_CPU_RAM, "CPU execution and scratch RAM");
	} else {
		mark_fail(FAIL_CPU_RAM, "CPU execution and scratch RAM", err);
	}

	err = print_device_id();
	if (err != 0) {
		mark_fail(FAIL_DEVICE_ID, "nRF54L15 device ID", err);
	}

	int64_t before = k_uptime_get();
	k_sleep(K_MSEC(100));
	int64_t elapsed = k_uptime_get() - before;
	if (elapsed >= 90 && elapsed <= 150) {
		mark_pass(PASS_KERNEL_TIMER, "kernel timer");
	} else {
		mark_fail(FAIL_KERNEL_TIMER, "kernel timer", (int)elapsed);
	}

	err = configure_gpio_inputs();
	if (err == 0) {
		mark_pass(PASS_GPIO_SETUP, "IMU_INT1 and TOUCH_INT GPIO setup");
		flowring_status.pass_bits |= PASS_TOUCH_INPUT;
	} else {
		mark_fail(FAIL_GPIO_SETUP, "GPIO setup", err);
	}

	err = imu_detect_and_configure();
	imu_ready = (err == 0);

	printk("\nLive readings start. Move the board, then touch/release AE1.\n");
	printk("Expected: acceleration changes; TOUCH changes 0<->1.\n\n");

	while (true) {
		if (imu_ready) {
			err = imu_read_sample();
			if (err != 0) {
				flowring_status.fail_bits |= FAIL_IMU_READ;
				flowring_status.last_error = err;
				printk("IMU read error=%d", err);
			}
		} else {
			printk("IMU unavailable");
		}

		int interrupt_level = gpio_pin_get_dt(&imu_int);
		int touch_level = gpio_pin_get_dt(&touch_out);
		if (interrupt_level >= 0) {
			flowring_status.imu_int1_level = (uint8_t)interrupt_level;
		}
		if (touch_level >= 0) {
			flowring_status.touch_level = (uint8_t)touch_level;
		}

		printk(" INT1=%d TOUCH=%d", interrupt_level, touch_level);
		if (touch_level >= 0 && touch_level != previous_touch) {
			printk(" %s", touch_level ? "<TOUCH ACTIVE>" : "<TOUCH RELEASED>");
			previous_touch = touch_level;
		}
		printk(" pass=0x%08x fail=0x%08x loop=%u\n",
		       flowring_status.pass_bits, flowring_status.fail_bits,
		       flowring_status.loop_count);

		flowring_status.loop_count++;
		k_sleep(K_SECONDS(1));
	}

	return 0;
}

