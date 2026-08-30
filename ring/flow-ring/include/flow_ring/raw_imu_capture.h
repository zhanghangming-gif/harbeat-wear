#ifndef FLOW_RING_RAW_IMU_CAPTURE_H_
#define FLOW_RING_RAW_IMU_CAPTURE_H_

int raw_imu_capture_init(void);
void raw_imu_capture_start(void);
void raw_imu_capture_stop_and_dump(void);

#endif /* FLOW_RING_RAW_IMU_CAPTURE_H_ */
