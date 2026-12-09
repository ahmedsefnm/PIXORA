cmake_minimum_required(VERSION 3.21)
project(PIXORANative VERSION 3.0.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
if(NOT CMAKE_CONFIGURATION_TYPES AND NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()
find_package(Qt6 6.8 REQUIRED COMPONENTS Widgets Network)
configure_file(app.rc.in "${CMAKE_CURRENT_BINARY_DIR}/app.rc" @ONLY)
add_executable(PIXORA WIN32 main.cpp resources.qrc "${CMAKE_CURRENT_BINARY_DIR}/app.rc")
target_link_libraries(PIXORA PRIVATE Qt6::Widgets Qt6::Network)
target_compile_definitions(PIXORA PRIVATE APP_VERSION="3.0.0")





