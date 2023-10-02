#define M5STACK_MPU6886 
// #define M5STACK_MPU9250 
// #define M5STACK_MPU6050
// #define M5STACK_200Q

#include <M5Stack.h>
#include <MadgwickAHRS.h>
#include <ros.h>
#include <geometry_msgs/PoseStamped.h>
#include <geometry_msgs/AccelStamped.h>
#include "BluetoothSerial.h"

BluetoothSerial client;
class BluetoothHardware {
  public:
    BluetoothHardware() {};
    void init() {
      client.begin("M5Stack");
    }
    int read() {
      return client.read();      
    }
    void write(uint8_t* data, int length) {
      for (int i = 0; i < length; i++)
        client.write(data[i]);
    }
    unsigned long time() {
      return millis(); // easy; did this one for you
    }
};

ros::NodeHandle_<BluetoothHardware> nh;
geometry_msgs::PoseStamped pose_msg;
geometry_msgs::AccelStamped accel_msg;
ros::Publisher pose_pub("pose", &pose_msg);
ros::Publisher accel_pub("accel", &accel_msg);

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

  accel_msg.accel.linear.x = acc[0];
  accel_msg.accel.linear.y = acc[1];
  accel_msg.accel.linear.z = acc[2];

  accel_pub.publish(&accel_msg) ;

  // M5.Lcd.setCursor(0, 20);
  // M5.Lcd.printf("%6.2f  %6.2f  %6.2f", gyro_x, gyro_y, gyro_z);
  // M5.Lcd.setCursor(0, 65);
  // M5.Lcd.printf(" %5.2f   %5.2f   %5.2f", acc[0], acc[1], acc[2]);
//  M5.Lcd.setCursor(0, 110);
//  M5.Lcd.printf(" %5.2f   %5.2f   %5.2f", filter.getRollRadians(), filter.getPitchRadians(), filter.getYawRadians());
}

//void setupWiFi() {
//  WiFi.begin(ssid, password);
//  Serial.print("\nConnecting to "); Serial.println(ssid);
//  uint8_t i = 0;
//  while (WiFi.status() != WL_CONNECTED && i++ < 20) delay(500);
//  if (i == 21) {
//    Serial.print("Could not connect to"); Serial.println(ssid);
//    while (1) delay(500);
//  }
//  Serial.print("Ready! Use ");
//  Serial.print(WiFi.localIP());
//  Serial.println(" to access client");
//}

void setup() {
  Serial.begin(115200);
  M5.begin();
  M5.Power.begin();
  M5.IMU.Init();
  M5.Lcd.fillScreen(BLACK);
  M5.Lcd.setCursor(0, 0);
  M5.Lcd.setTextColor(GREEN , BLACK);
  M5.Lcd.setTextSize(2);
  M5.Lcd.println("rosserial bluetooth");
  nh.initNode();
  nh.advertise(pose_pub);
  nh.advertise(accel_pub);
  const int timer_hz = 10;

  timer = timerBegin(0, 80, true);
  timerAttachInterrupt(timer, &onTimer, true);
  timerAlarmWrite(timer, 1000000 / timer_hz, true);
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

  filter.begin(timer_hz); //100Hz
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
