#!/usr/bin/env python

import rospy
import logging

from std_msgs.msg import Empty
from sensor_msgs.msg import Imu

import numpy as np

# https://stackoverflow.com/questions/22583391/peak-signal-detection-in-realtime-timeseries-data/56451135#56451135
class real_time_peak_detection():
    def __init__(self, array, lag, threshold, influence):
        self.y = list(array)
        self.length = len(self.y)
        self.lag = lag
        self.threshold = threshold
        self.influence = influence
        self.signals = [0] * len(self.y)
        self.filteredY = np.array(self.y).tolist()
        self.avgFilter = [0] * len(self.y)
        self.stdFilter = [0] * len(self.y)
        self.avgFilter[self.lag - 1] = np.mean(self.y[0:self.lag]).tolist()
        self.stdFilter[self.lag - 1] = np.std(self.y[0:self.lag]).tolist()

    def thresholding_algo(self, new_value):
        self.y.append(new_value)
        i = len(self.y) - 1
        self.length = len(self.y)
        if i < self.lag:
            return 0
        elif i == self.lag:
            self.signals = [0] * len(self.y)
            self.filteredY = np.array(self.y).tolist()
            self.avgFilter = [0] * len(self.y)
            self.stdFilter = [0] * len(self.y)
            self.avgFilter[self.lag] = np.mean(self.y[0:self.lag]).tolist()
            self.stdFilter[self.lag] = np.std(self.y[0:self.lag]).tolist()
            return 0

        self.signals += [0]
        self.filteredY += [0]
        self.avgFilter += [0]
        self.stdFilter += [0]

        if abs(self.y[i] - self.avgFilter[i - 1]) > (self.threshold * self.stdFilter[i - 1]):

            if self.y[i] > self.avgFilter[i - 1]:
                self.signals[i] = 1
            else:
                self.signals[i] = -1

            self.filteredY[i] = self.influence * self.y[i] + \
                (1 - self.influence) * self.filteredY[i - 1]
            self.avgFilter[i] = np.mean(self.filteredY[(i - self.lag):i])
            self.stdFilter[i] = np.std(self.filteredY[(i - self.lag):i])
        else:
            self.signals[i] = 0
            self.filteredY[i] = self.y[i]
            self.avgFilter[i] = np.mean(self.filteredY[(i - self.lag):i])
            self.stdFilter[i] = np.std(self.filteredY[(i - self.lag):i])

        return self.signals[i]

class accelNode():
    def __init__(self):
        data = [0]*100
        lag = rospy.get_param("~lag",30)
        threshold = rospy.get_param("~threshold", 5.0)
        influence = rospy.get_param("~influence", 1.0)
        self.log_throttle = rospy.get_param("~log_throttle", 5.0)
        rospy.loginfo("start {} lag:{:8.4f} threshould:{:8.4f} influence:{:8.4f}".format(rospy.get_name(), lag, threshold, influence))
        self.r = real_time_peak_detection(data, lag, threshold, influence)
        self.sub = rospy.Subscriber("/imu/data_raw", Imu, self.callback, queue_size=1)
        self.pub = rospy.Publisher('/aibo_driver/trigger', Empty, queue_size=1)
    
    def callback(self, msg):
        data = np.linalg.norm(np.array([msg.linear_acceleration.x,
                                        msg.linear_acceleration.y,
                                        msg.linear_acceleration.z]))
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


