OIDN ?= /opt/oidn/oidn-2.3.3.x86_64.linux
CXXFLAGS = -O3 -march=native -fopenmp -std=c++17 -I$(OIDN)/include -Wno-unused-result
LDFLAGS = -L$(OIDN)/lib -lOpenImageDenoise -lembree4 -Wl,-rpath,$(OIDN)/lib -fopenmp

realrender: src/*.h src/main.cpp
	$(CXX) $(CXXFLAGS) src/main.cpp -o $@ $(LDFLAGS)
