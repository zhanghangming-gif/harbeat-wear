cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})

project(flow_ring)

target_include_directories(app PRIVATE include)
target_compile_definitions(app PRIVATE
  FLOW_RING_FIRMWARE_VERSION="${APP_VERSION_STRING}"
  FLOW_RING_DIAGNOSTIC_SCHEMA_VERSION=1
)

target_sources(app PRIVATE
  src/main.c
  src/app_state.c
  src/app_controller.c
  src/board_io.c
  src/haptic_mock_led.c
  src/imu_sampler.c
  src/gesture_engine.c
  src/usb_ack.c
  src/gate2_imu_power.c
  src/battery_monitor.c
  src/ring_protocol.c
  src/ring_ble.c
  src/diagnostics.c
)

target_sources_ifdef(CONFIG_FLOW_RING_RAW_IMU_CAPTURE app PRIVATE
  src/raw_imu_capture.c
)

target_sources_ifdef(CONFIG_FLOW_RING_NFC app PRIVATE
  src/ring_nfc.c
)
