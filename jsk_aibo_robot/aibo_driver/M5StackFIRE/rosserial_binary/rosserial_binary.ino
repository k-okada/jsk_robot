//
// display text from roseus
// how to use
// roscore
// rosrun rosserial_python serial_node.py _baud:=60800 _port:=/dev/ttyUSB0
// roseus m5stack_send_binary.l
//
// #define M5STACK_MPU6886 
// #define M5STACK_MPU9250 
// #define M5STACK_MPU6050
// #define M5STACK_200Q

#define M5STACK_200Q

#include <M5Stack.h>
#include <ros.h>
#include <std_msgs/ByteMultiArray.h>
#include <stdio.h>
#include <string>

void bytearrayCallback(const std_msgs::ByteMultiArray& msg)
{
  std::string hex_str;
  std::string char_str;

  for (int i = 0; i < msg.data_length; ++i) {
    char tmp_str[10];
    sprintf(tmp_str, "%X ", msg.data[i]);
    hex_str += std::string(tmp_str);
    sprintf(tmp_str, "%c ", msg.data[i]);
    char_str += std::string(tmp_str);
  }

  M5.Lcd.fillScreen(BLACK);
  M5.Lcd.setCursor(0, 0);
  M5.Lcd.printf("%s", hex_str.c_str());
  M5.Lcd.setCursor(0, 120);
  M5.Lcd.printf("%s", char_str.c_str());
}


ros::NodeHandle nh;
ros::Subscriber<std_msgs::ByteMultiArray> sub("byte_array", &bytearrayCallback);

void setup() {
  M5.begin();
  M5.Power.begin();
  M5.Lcd.fillScreen(BLACK);
  M5.Lcd.setTextColor(GREEN , BLACK);
  M5.Lcd.setTextSize(2);

  nh.getHardware()->setBaud(460800);
  nh.initNode();
  nh.subscribe(sub);
}

void loop() {
  nh.spinOnce();
  M5.update();
}
