#include <errno.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/random/random.h>
#include <zephyr/settings/settings.h>

#include <flow_ring/ring_ble.h>
#include <flow_ring/gesture_profile.h>

LOG_MODULE_REGISTER(ring_ble, LOG_LEVEL_INF);

#define RING_SERVICE_UUID_VAL \
	BT_UUID_128_ENCODE(0x464c4f57, 0x0002, 0x4f57, 0x8101, UINT64_C(0x000000000001))
#define RING_EVENT_UUID_VAL \
	BT_UUID_128_ENCODE(0x464c4f57, 0x0002, 0x4f57, 0x8101, UINT64_C(0x000000000002))
#define RING_ACK_UUID_VAL \
	BT_UUID_128_ENCODE(0x464c4f57, 0x0002, 0x4f57, 0x8101, UINT64_C(0x000000000003))
#define RING_STATUS_UUID_VAL \
	BT_UUID_128_ENCODE(0x464c4f57, 0x0002, 0x4f57, 0x8101, UINT64_C(0x000000000004))
#define RING_CONFIG_UUID_VAL \
	BT_UUID_128_ENCODE(0x464c4f57, 0x0002, 0x4f57, 0x8101, UINT64_C(0x000000000005))

static const struct bt_uuid_128 service_uuid = BT_UUID_INIT_128(RING_SERVICE_UUID_VAL);
static const struct bt_uuid_128 event_uuid = BT_UUID_INIT_128(RING_EVENT_UUID_VAL);
static const struct bt_uuid_128 ack_uuid = BT_UUID_INIT_128(RING_ACK_UUID_VAL);
static const struct bt_uuid_128 status_uuid = BT_UUID_INIT_128(RING_STATUS_UUID_VAL);
static const struct bt_uuid_128 config_uuid = BT_UUID_INIT_128(RING_CONFIG_UUID_VAL);

static struct bt_conn *current_conn;
static ring_ble_event_handler_t event_handler;
static struct bt_gatt_indicate_params indication_params;
static uint8_t indication_buffer[RING_EVENT_MAX_ENCODED_SIZE];
static size_t indication_length;
static bool indication_in_flight;
static struct ring_gesture_event pending_event;
static bool pending_valid;
static char boot_id[RING_BOOT_ID_HEX_LEN + 1U];
static uint32_t next_event_id;
static char device_name[CONFIG_BT_DEVICE_NAME_MAX + 1U];
static uint8_t status_buffer[RING_STATUS_MAX_ENCODED_SIZE];
static size_t status_length;
static struct ring_config active_config = {
	.gesture_profile_version = FLOW_RING_GESTURE_PROFILE_VERSION,
	.sensitivity = 2U,
	.raw_imu_enabled = false,
};
static uint8_t config_buffer[RING_CONFIG_MAX_ENCODED_SIZE];
static size_t config_length;
static struct k_work_delayable pairing_window_work;
static struct k_work_delayable advertising_work;
static bool pairing_window_open;
static uint8_t bond_count;

static void regenerate_event_sequence(void)
{
	uint64_t random_boot;

	sys_rand_get(&random_boot, sizeof(random_boot));
	(void)snprintf(boot_id, sizeof(boot_id), "%016llx", random_boot);
	next_event_id = sys_rand32_get();
	if (next_event_id == 0U) {
		next_event_id = 1U;
	}
}

static void emit_event(const struct ring_ble_event *event)
{
	if (event_handler != NULL) {
		event_handler(event);
	}
}

static ssize_t status_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   void *buf, uint16_t len, uint16_t offset)
{
	return bt_gatt_attr_read(conn, attr, buf, len, offset, status_buffer, status_length);
}

static ssize_t config_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   void *buf, uint16_t len, uint16_t offset)
{
	return bt_gatt_attr_read(conn, attr, buf, len, offset, config_buffer, config_length);
}

static ssize_t ack_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			 const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	struct ring_ble_event event = { .type = RING_BLE_EVENT_ACK };
	int err;

	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	if (offset != 0U || (flags & BT_GATT_WRITE_FLAG_PREPARE) != 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	err = ring_protocol_decode_ack(buf, len, &event.ack);
	if (err != 0) {
		LOG_WRN("ACK rejected protocol_err=%d", err);
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}
	if (!pending_valid || event.ack.event_id != pending_event.event_id ||
	    strcmp(event.ack.boot_id, pending_event.boot_id) != 0) {
		LOG_WRN("ACK does not match pending event");
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}
	emit_event(&event);
	return len;
}

static ssize_t config_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			    const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	struct ring_config requested;
	int err;

	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	if (offset != 0U || (flags & BT_GATT_WRITE_FLAG_PREPARE) != 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	err = ring_protocol_decode_config(buf, len, &requested);
	if (err != 0 || requested.gesture_profile_version != FLOW_RING_GESTURE_PROFILE_VERSION ||
	    (requested.raw_imu_enabled && !IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT))) {
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}
	active_config = requested;
	err = ring_protocol_encode_config(&active_config, config_buffer, sizeof(config_buffer),
					  &config_length);
	if (err != 0) {
		return BT_GATT_ERR(BT_ATT_ERR_UNLIKELY);
	}
	LOG_INF("config profile=%u sensitivity=%u raw_imu=%u",
		active_config.gesture_profile_version, active_config.sensitivity,
		active_config.raw_imu_enabled);
	return len;
}

static void event_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("event indications %s", value == BT_GATT_CCC_INDICATE ? "enabled" : "disabled");
}

static void status_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("status notifications %s", value == BT_GATT_CCC_NOTIFY ? "enabled" : "disabled");
}

BT_GATT_SERVICE_DEFINE(ring_service,
	BT_GATT_PRIMARY_SERVICE(&service_uuid),
	BT_GATT_CHARACTERISTIC(&event_uuid.uuid, BT_GATT_CHRC_INDICATE,
			       BT_GATT_PERM_NONE, NULL, NULL, NULL),
	BT_GATT_CCC(event_ccc_changed,
		    BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT),
	BT_GATT_CHARACTERISTIC(&ack_uuid.uuid, BT_GATT_CHRC_WRITE,
			       BT_GATT_PERM_WRITE_ENCRYPT, NULL, ack_write, NULL),
	BT_GATT_CHARACTERISTIC(&status_uuid.uuid, BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_READ_ENCRYPT, status_read, NULL, NULL),
	BT_GATT_CCC(status_ccc_changed,
		    BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT),
	BT_GATT_CHARACTERISTIC(&config_uuid.uuid, BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE,
			       BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT,
			       config_read, config_write, NULL)
);

static void indication_complete(struct bt_conn *conn,
				struct bt_gatt_indicate_params *params, uint8_t err)
{
	struct ring_ble_event event = {
		.type = err == 0U ? RING_BLE_EVENT_INDICATION_CONFIRMED :
					 RING_BLE_EVENT_INDICATION_FAILED,
	};

	ARG_UNUSED(conn);
	ARG_UNUSED(params);
	LOG_INF("event indication %s err=%u", err == 0U ? "confirmed" : "failed", err);
	emit_event(&event);
}

static void indication_destroy(struct bt_gatt_indicate_params *params)
{
	ARG_UNUSED(params);
	indication_in_flight = false;
}

static int indicate_pending(void)
{
	int err;

	if (current_conn == NULL || !pending_valid || indication_in_flight) {
		return -EAGAIN;
	}
	indication_params.attr = &ring_service.attrs[2];
	indication_params.func = indication_complete;
	indication_params.destroy = indication_destroy;
	indication_params.data = indication_buffer;
	indication_params.len = indication_length;
	err = bt_gatt_indicate(current_conn, &indication_params);
	if (err == 0) {
		indication_in_flight = true;
	}
	return err;
}

static void connected(struct bt_conn *conn, uint8_t conn_err)
{
	struct ring_ble_event event = { .type = RING_BLE_EVENT_CONNECTED };
	struct bt_conn_info info;
	int err;

	if (conn_err != 0U) {
		LOG_WRN("connect failed err=0x%02x", conn_err);
		return;
	}
	(void)k_work_cancel_delayable(&advertising_work);
	LOG_INF("connect callback peer=%s", bt_conn_dst_str(conn));
	current_conn = bt_conn_ref(conn);
	LOG_INF("connected peer=%s", bt_conn_dst_str(conn));
	err = bt_conn_get_info(conn, &info);
	if (err == 0 && info.type == BT_CONN_TYPE_LE) {
		LOG_INF("initial connection parameters interval_us=%u latency=%u timeout_ms=%u",
			info.le.interval_us, info.le.latency, info.le.timeout * 10U);
	} else {
		LOG_WRN("initial connection parameter read failed err=%d", err);
	}
	err = bt_conn_set_security(conn, BT_SECURITY_L2);
	if (err != 0 && err != -EALREADY) {
		LOG_WRN("security request failed peer=%s err=%d", bt_conn_dst_str(conn), err);
	}
	emit_event(&event);
}

static int start_advertising(void);

static void advertising_work_handler(struct k_work *work)
{
	int err;

	ARG_UNUSED(work);
	err = start_advertising();
	if (err != 0 && err != -EALREADY &&
	    (bond_count > 0U || pairing_window_open ||
	     IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT))) {
		LOG_WRN("advertising retry err=%d", err);
		(void)k_work_reschedule(&advertising_work, K_MSEC(500));
	}
}

static void disconnected(struct bt_conn *conn, uint8_t reason)
{
	struct ring_ble_event event = { .type = RING_BLE_EVENT_DISCONNECTED };

	ARG_UNUSED(conn);
	LOG_INF("disconnected reason=0x%02x", reason);
	if (current_conn != NULL) {
		bt_conn_unref(current_conn);
		current_conn = NULL;
	}
	indication_in_flight = false;
	emit_event(&event);
	if (bond_count > 0U || pairing_window_open ||
	    IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT)) {
		/* Let the host release the old connection object before allocating the
		 * connectable advertiser's pending connection object.  Starting directly
		 * from the disconnect callback can fail with CONFIG_BT_MAX_CONN=1.
		 */
		(void)k_work_reschedule(&advertising_work, K_MSEC(100));
	}
}

static void security_changed(struct bt_conn *conn, bt_security_t level,
			     enum bt_security_err err)
{
	LOG_INF("security changed peer=%s level=%u err=%d", bt_conn_dst_str(conn),
		level, err);
}

static void le_param_updated(struct bt_conn *conn, uint16_t interval,
			     uint16_t latency, uint16_t timeout)
{
	ARG_UNUSED(conn);
	LOG_INF("connection parameters interval_units=%u interval_us=%u latency=%u timeout_ms=%u",
		interval, interval * 1250U, latency, timeout * 10U);
}

BT_CONN_CB_DEFINE(connection_callbacks) = {
	.connected = connected,
	.disconnected = disconnected,
	.security_changed = security_changed,
	.le_param_updated = le_param_updated,
};

static void pairing_complete(struct bt_conn *conn, bool bonded)
{
	if (bonded) {
		bond_count = 1U;
		pairing_window_open = false;
		(void)k_work_cancel_delayable(&pairing_window_work);
		(void)bt_le_filter_accept_list_add(bt_conn_get_dst(conn));
	}
	LOG_INF("pairing complete bonded=%u", bonded);
}

static void pairing_failed(struct bt_conn *conn, enum bt_security_err reason)
{
	LOG_WRN("pairing failed peer=%s reason=%d", bt_conn_dst_str(conn), reason);
}

static struct bt_conn_auth_info_cb auth_info_callbacks = {
	.pairing_complete = pairing_complete,
	.pairing_failed = pairing_failed,
};

static void add_bond(const struct bt_bond_info *info, void *user_data)
{
	ARG_UNUSED(user_data);
	if (bt_le_filter_accept_list_add(&info->addr) == 0) {
		bond_count++;
	}
}

static int start_advertising(void)
{
	struct bt_le_adv_param parameters = *BT_LE_ADV_CONN_FAST_2;
	const struct bt_data advertising[] = {
		BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
		BT_DATA_BYTES(BT_DATA_UUID128_ALL, RING_SERVICE_UUID_VAL),
	};
	const struct bt_data scan_response[] = {
		BT_DATA(BT_DATA_NAME_COMPLETE, device_name, strlen(device_name)),
	};

	if (bond_count > 0U && !IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT)) {
		parameters.options |= BT_LE_ADV_OPT_FILTER_CONN | BT_LE_ADV_OPT_FILTER_SCAN_REQ;
	}
	int err = bt_le_adv_start(&parameters, advertising, ARRAY_SIZE(advertising),
				  scan_response, ARRAY_SIZE(scan_response));
	LOG_INF("advertising start err=%d bonds=%u pairing_window=%u", err,
		bond_count, pairing_window_open);
	return err;
}

static void pairing_window_timeout(struct k_work *work)
{
	ARG_UNUSED(work);
	if (IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT)) {
		LOG_INF("pairing window retained in development mode");
		return;
	}
	pairing_window_open = false;
	if (current_conn == NULL && bond_count == 0U) {
		(void)bt_le_adv_stop();
		LOG_INF("pairing window closed");
	}
}

int ring_ble_init(ring_ble_event_handler_t handler)
{
	bt_addr_le_t addresses[1];
	size_t count = ARRAY_SIZE(addresses);
	int err;

	event_handler = handler;
	err = bt_enable(NULL);
	LOG_INF("bt_enable err=%d", err);
	if (err != 0) {
		return err;
	}
	if (IS_ENABLED(CONFIG_SETTINGS)) {
		err = settings_load();
		if (err != 0) {
			return err;
		}
	}
	bt_id_get(addresses, &count);
	if (count == 0U) {
		return -ENODEV;
	}
	(void)snprintf(device_name, sizeof(device_name), "FLOW-RING-%02X%02X",
		       addresses[0].a.val[1], addresses[0].a.val[0]);
	err = bt_set_name(device_name);
	if (err != 0) {
		return err;
	}

	regenerate_event_sequence();

	err = bt_conn_auth_info_cb_register(&auth_info_callbacks);
	LOG_INF("auth callbacks register err=%d", err);
	if (err != 0) {
		return err;
	}
	(void)bt_le_filter_accept_list_clear();
	bond_count = 0U;
	bt_foreach_bond(BT_ID_DEFAULT, add_bond, NULL);
	if (IS_ENABLED(CONFIG_FLOW_RING_DEVELOPMENT)) {
		bond_count = 0U;
	}
	pairing_window_open = bond_count == 0U;
	k_work_init_delayable(&advertising_work, advertising_work_handler);
	k_work_init_delayable(&pairing_window_work, pairing_window_timeout);
	if (pairing_window_open) {
		(void)k_work_reschedule(&pairing_window_work, K_SECONDS(120));
	}

	err = ring_protocol_encode_config(&active_config, config_buffer, sizeof(config_buffer),
					  &config_length);
	if (err != 0) {
		return err;
	}
	err = start_advertising();
	if (err != 0) {
		return err;
	}
	LOG_INF("ready name=%s boot_id=%s bonds=%u pairing_window_s=%u", device_name,
		boot_id, bond_count, pairing_window_open ? 120U : 0U);
	return 0;
}

bool ring_ble_is_ready(void)
{
	struct bt_conn_info info;

	if (current_conn == NULL || bt_conn_get_info(current_conn, &info) != 0 ||
	    info.security.level < BT_SECURITY_L2) {
		return false;
	}
	return bt_gatt_is_subscribed(current_conn, &ring_service.attrs[2], BT_GATT_CCC_INDICATE);
}

int ring_ble_send_gesture(enum ring_gesture gesture, uint8_t confidence_q8,
			  uint8_t battery_pct, struct ring_gesture_event *sent_event)
{
	int err;

	if (!ring_ble_is_ready() || pending_valid) {
		return -EAGAIN;
	}
	memset(&pending_event, 0, sizeof(pending_event));
	strcpy(pending_event.boot_id, boot_id);
	pending_event.event_id = next_event_id++;
	if (next_event_id == 0U) {
		regenerate_event_sequence();
	}
	pending_event.gesture = gesture;
	pending_event.confidence_q8 = confidence_q8;
	pending_event.battery_pct = battery_pct;
	pending_event.uptime_ms = (uint64_t)k_uptime_get();
	err = ring_protocol_encode_event(&pending_event, indication_buffer,
					 sizeof(indication_buffer), &indication_length);
	if (err != 0) {
		return err;
	}
	pending_valid = true;
	if (sent_event != NULL) {
		*sent_event = pending_event;
	}
	err = indicate_pending();
	if (err != 0) {
		pending_valid = false;
	}
	return err;
}

int ring_ble_retry_pending(void)
{
	return indicate_pending();
}

void ring_ble_clear_pending(void)
{
	pending_valid = false;
	memset(&pending_event, 0, sizeof(pending_event));
}

void ring_ble_update_status(const struct ring_status *status)
{
	if (ring_protocol_encode_status(status, status_buffer, sizeof(status_buffer),
					&status_length) != 0) {
		return;
	}
	if (current_conn != NULL &&
	    bt_gatt_is_subscribed(current_conn, &ring_service.attrs[7], BT_GATT_CCC_NOTIFY)) {
		(void)bt_gatt_notify(current_conn, &ring_service.attrs[7], status_buffer, status_length);
	}
}

void ring_ble_update_battery(uint8_t battery_pct)
{
	(void)bt_bas_set_battery_level(battery_pct);
}

const char *ring_ble_device_name(void)
{
	return device_name;
}

const char *ring_ble_boot_id(void)
{
	return boot_id;
}
