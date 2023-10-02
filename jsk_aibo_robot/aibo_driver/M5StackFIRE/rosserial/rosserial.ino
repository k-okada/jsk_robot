#define M5STACK_MPU6886 
// #define M5STACK_MPU9250 
// #define M5STACK_MPU6050
// #define M5STACK_200Q

#include <M5Stack.h>
#include <MadgwickAHRS.h>
#include <ros.h>
#include <geometry_msgs/PoseStamped.h>

TFT_eSprite img = TFT_eSprite(&M5.Lcd);
ros::NodeHandle nh;

geometry_msgs::PoseStamped pose_msg;
ros::Publisher pose_pub("pose", &pose_msg);

float acc[3], gyro[3];
float gyro_offset[3] = {0.0, 0.0, 0.0};
Madgwick filter;
//const float gyro_scale_factor = 2.7993;
const float gyro_scale_factor = 1;

volatile int interruptCounter = 0;
hw_timer_t * timer = NULL;
portMUX_TYPE timerMux = portMUX_INITIALIZER_UNLOCKED;

void IRAM_ATTR onTimer() {
  portENTER_CRITICAL_ISR(&timerMux);
  interruptCounter++;
  portEXIT_CRITICAL_ISR(&timerMux);
}

void timerCallback()
{
  M5.IMU.getGyroData(&gyro[0], &gyro[1], &gyro[2]);
  M5.IMU.getAccelData(&acc[0], &acc[1], &acc[2]);

  float gyro_x = (gyro[0] - gyro_offset[0]) * gyro_scale_factor;
  float gyro_y = (gyro[1] - gyro_offset[1]) * gyro_scale_factor;
  float gyro_z = (gyro[2] - gyro_offset[2]) * gyro_scale_factor;
  filter.updateIMU(gyro_x, gyro_y, gyro_z, acc[0], acc[1], acc[2]);

  pose_msg.pose.orientation.x = filter.getQuat(1);
  pose_msg.pose.orientation.y = filter.getQuat(2);
  pose_msg.pose.orientation.z = filter.getQuat(3);
  pose_msg.pose.orientation.w = filter.getQuat(0);
  pose_msg.header.stamp = nh.now();
  // pose_msg.header.frame_id = "/world";
  pose_msg.header.frame_id = "map";

  pose_pub.publish(&pose_msg);

/*
  M5.Lcd.setCursor(0, 20);
  M5.Lcd.printf("%6.2f  %6.2f  %6.2f", gyro_x, gyro_y, gyro_z);
  M5.Lcd.setCursor(0, 65);
  M5.Lcd.printf(" %5.2f   %5.2f   %5.2f", acc[0], acc[1], acc[2]);
  M5.Lcd.setCursor(0, 110);
  M5.Lcd.printf(" %5.2f   %5.2f   %5.2f", filter.getRollRadians(), filter.getPitchRadians(), filter.getYawRadians());
 */
 
}

void setup() {
  M5.begin();
  M5.Power.begin();
  M5.IMU.Init();
  M5.Lcd.fillScreen(BLACK);
  M5.Lcd.setTextColor(GREEN , BLACK);
  M5.Lcd.setTextSize(2);
  M5.Lcd.println("rosserial test");

  nh.getHardware()->setBaud(460800);
  nh.initNode();
  nh.advertise(pose_pub);

  timer = timerBegin(0, 80, true);
  timerAttachInterrupt(timer, &onTimer, true);
  timerAlarmWrite(timer, 1000000 / 100, true);
  timerAlarmEnable(timer);

  // gyro calibration
  const int CALIB_COUNT = 1000;
  for (int i = 0; i < CALIB_COUNT; ++i) {
    M5.IMU.getGyroData(&gyro[0], &gyro[1], &gyro[2]);
    gyro_offset[0] += gyro[0];
    gyro_offset[1] += gyro[1];
    gyro_offset[2] += gyro[2];
  }
  for (int i = 0; i < 3; ++i) {
    gyro_offset[i] /= CALIB_COUNT;
  } 

  filter.begin(100); //100Hz
}

void loop() {
  nh.spinOnce();
  M5.update();
  if (interruptCounter > 0) {
    portENTER_CRITICAL(&timerMux);
    interruptCounter--;
    portEXIT_CRITICAL(&timerMux);
    timerCallback();
  }
}
