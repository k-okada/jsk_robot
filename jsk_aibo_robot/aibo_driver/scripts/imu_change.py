#!/usr/bin/env python

import rospy
import logging

from std_msgs.msg import Empty
from sensor_msgs.msg import Imu

import numpy as np

# https://stackoverflow.com/questions/22583391/peak-signal-detection-in-realtime-timeseries-data/56451135#56451135
class real_time_peak_detection():
    def __init__(self, lag, threshold, influence):
        self.index = 0
        self.lag = lag
        self.threshold = threshold
        self.influence = influence
        self.signals = 0
        self.filteredY = [0]*self.lag
        self.avgFilter = 0
        self.stdFilter = 0

    def thresholding_algo(self, new_value):
        signal = 0
        if self.index < self.lag-1:
            self.filteredY[self.index] = new_value
            self.index += 1
            self.avgFilter = np.mean(self.filteredY)
            self.stdFilter = np.std(self.filteredY)
            return signal

        i = self.index

        if abs(new_value - self.avgFilter) > (self.threshold * self.stdFilter):

            if new_value > self.avgFilter:
                signal = 1
            else:
                signal = -1

            self.filteredY[i] = self.influence * new_value + \
                (1 - self.influence) * self.filteredY[i - 1]
        else:
            signal = 0
            self.filteredY[i] = new_value

        self.avgFilter = np.mean(self.filteredY)
        self.stdFilter = np.std(self.filteredY)

        return signal

class accelNode():
    def __init__(self):
        self.lag = rospy.get_param("~lag",30)
        self.threshold = rospy.get_param("~threshold", 5.0)
        self.influence = rospy.get_param("~influence", 1.0)
        self.log_throttle = rospy.get_param("~log_throttle", 5.0)
        rospy.loginfo("start {} lag:{:8.4f} threshould:{:8.4f} influence:{:8.4f}".format(rospy.get_name(), self.lag, self.threshold, self.influence))
        self.r = real_time_peak_detection(self.lag, self.threshold, self.influence)
        self.sub = rospy.Subscriber("/imu/data_raw", Imu, self.callback, queue_size=1)
        self.pub = rospy.Publisher('/aibo_driver/trigger', Empty, queue_size=1)

    def callback(self, msg):
        data = np.linalg.norm(np.array([msg.linear_acceleration.x,
                                        msg.linear_acceleration.y,
                                        msg.linear_acceleration.z]))
        if self.r.index == self.lag-2:
            rospy.loginfo("real_time_peak_detection started")
        output = self.r.thresholding_algo(data)
        rospy.logdebug_throttle(self.log_throttle, "x:{:8.4f} y:{:8.4f} z:{:8.4f} norm:{:8.4f} {:2}".format(msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z, data, output))
        # rospy.logdebug("x:{:8.4f} y:{:8.4f} z:{:8.4f} norm:{:8.4f} {:2}".format(msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z, data, output))

        # rospy.logerr([len(self.r.y), self.r.lag, self.r.length])
        if output != 0:
            self.pub.publish()


if __name__ == "__main__":
    rospy.init_node('imu_change_node')
    logger = logging.getLogger('rosout')
    logger.setLevel(rospy.impl.rosout._rospy_to_logging_levels[rospy.DEBUG])

    node = accelNode()

    rospy.spin()
