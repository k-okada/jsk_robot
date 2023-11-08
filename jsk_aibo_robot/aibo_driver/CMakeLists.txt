cmake_minimum_required(VERSION 3.0.2)
project(aibo_driver)

find_package(catkin REQUIRED COMPONENTS std_msgs message_generation)

## This macro ensures modules and global scripts declared therein get installed
catkin_python_setup()

################################################
## Declare ROS messages, services and actions ##
################################################

## Generate messages in the 'msg' folder
add_message_files(
  FILES
  BitingStatus.msg BodyTouchedStatus.msg FoundObjects.msg FoundObjectsStatus.msg HungryStatus.msg
  NameCalledStatus.msg PawPadsStatus.msg PostureStatus.msg SleepyStatus.msg VoiceCommandStatus.msg
)

## Generate added messages and services with any dependencies listed here
generate_messages(DEPENDENCIES std_msgs)

###################################
## catkin specific configuration ##
###################################

## The catkin_package macro generates cmake config files for your package
catkin_package(
  CATKIN_DEPENDS message_runtime)

###########
## Build ##
###########

#############
## Install ##
#############

## Mark executable scripts (Python etc.) for installation in contrast to setup.py
catkin_install_python(PROGRAMS
   scripts/aibo_driver
   DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
   )

## Mark other files for installation (e.g. launch and bag files, etc.)
install(DIRECTORY launch
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}
  )

#############
## Testing ##
#############
