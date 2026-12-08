cmake_minimum_required(VERSION 3.8)
project(aibo2_driver)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

ament_python_install_package(${PROJECT_NAME} PACKAGE_DIR src/${PROJECT_NAME})

install(PROGRAMS
  scripts/aibo2_driver
  scripts/status_dashboard.py
  DESTINATION lib/${PROJECT_NAME}
)

# sample/: standalone scripts exercising individual aibo-sdk APIs one at a
# time (not part of the main aibo2_driver process) -- for trying techniques
# out, not for production use.
install(PROGRAMS
  sample/sample_cmd_vel.py
  sample/sample_nav2.py
  sample/sample_speak.py
  sample/sample_bark.py
  sample/sample_recognition_view.py
  sample/sample_voice_audio.py
  sample/sample_speech_recognition.py
  sample/sample_approach.py
  sample/sample_look_at.py
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY launch
  DESTINATION share/${PROJECT_NAME}
)

# Saved rqt perspective (Robot Steering, Image View, Message Publisher with
# per-button presets, Topic Monitor and Runtime Monitor, already added and
# arranged) -- see README's Dashboard section for how to use it.
install(DIRECTORY resource
  DESTINATION share/${PROJECT_NAME}
)

# diagnostic_aggregator Analyzers config, for rqt_robot_monitor -- see
# README's Dashboard section.
install(DIRECTORY config
  DESTINATION share/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
