# fork: hr_update. GPU rendering in Cycles on NVIDIA, without the CUDA toolkit or the OptiX SDK.
#
# Included by intern/cycles/CMakeLists.txt just before it looks for OptiX. A plain build has no GPU
# kernels and no OptiX, so Cycles finds no GPU. The kernels are the official ones for this release
# (gpu_kernels.py), which fit because our Cycles code is the release's.

# A function, so blender_version.cmake's other variables do not leak into Blender's build.
function(hr_gpu_kernels)
  # Sets OPTIX_VERSION, the version the official kernels are built with.
  include(${CMAKE_SOURCE_DIR}/build_files/buildbot/config/blender_version.cmake)
  set(release ${BLENDER_VERSION}.${BLENDER_VERSION_PATCH})
  set(folder ${CMAKE_BINARY_DIR}/hr_gpu/${release}-optix-${OPTIX_VERSION})

  if(NOT EXISTS ${folder}/done)
    message(STATUS "Downloading the Cycles GPU kernels for Blender ${release} (35 MB)")
    # PYTHON_EXECUTABLE has a generator expression for debug builds, which is no use here.
    string(REGEX REPLACE "\\$<.*>" "" python "${PYTHON_EXECUTABLE}")
    execute_process(
      COMMAND ${python} -I ${CMAKE_SOURCE_DIR}/scripts/fork/gpu_kernels.py
              ${release} ${OPTIX_VERSION} ${folder}
      RESULT_VARIABLE result
    )
    if(NOT result EQUAL 0)
      # Stop here: going on would give a Blender that has silently lost the GPU.
      message(FATAL_ERROR "Error: could not download the Cycles GPU kernels (${result})")
    endif()
  endif()

  # Search again: the cache may hold "not found" or the headers of an earlier release.
  unset(OPTIX_INCLUDE_DIR CACHE)
  set(OPTIX_ROOT_DIR ${folder}/optix PARENT_SCOPE)
  file(GLOB kernels ${folder}/lib/*.zst)
  delayed_install("" "${kernels}" ${CYCLES_INSTALL_PATH}/lib)
endfunction()

if(WIN32 AND WITH_CYCLES_DEVICE_CUDA AND NOT WITH_CYCLES_CUDA_BINARIES AND
   NOT CMAKE_SYSTEM_PROCESSOR STREQUAL "ARM64")
  hr_gpu_kernels()
endif()
