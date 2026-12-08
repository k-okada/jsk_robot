cmake_minimum_required(VERSION 3.8)
project(aibo_apps)

find_package(ament_cmake REQUIRED)

install(PROGRAMS
  scripts/aibo_apps_dispatcher
  scripts/example_app
  scripts/janken_app
  scripts/hi_low_app
  DESTINATION lib/${PROJECT_NAME}
)

# sibling module imported by janken_app/hi_low_app via sys.path, not an
# executable itself
install(FILES
  scripts/aibo_apps_common.py
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY launch
  DESTINATION share/${PROJECT_NAME}
)

install(DIRECTORY config
  DESTINATION share/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
