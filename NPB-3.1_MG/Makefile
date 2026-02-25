SHELL=/bin/sh
BENCHMARK=mg
BENCHMARKU=MG

include ../config/make.def

OBJS = mg.o ${COMMON}/print_results.o  \
       ${COMMON}/${RAND}.o ${COMMON}/timers.o ${COMMON}/wtime.o

include ../sys/make.common

#${PROGRAM}: config ${OBJS}
build: config ${OBJS}
	${FLINK} ${FLINKFLAGS} -o ${PROGRAM} ${OBJS} ${F_LIB}

run:
	${PROGRAM}

sysinfo:
	@echo "System Information:"
	@echo "  Hostname: $$(hostname)"
	@if command -v lscpu >/dev/null 2>&1; then \
		lscpu; \
	fi

profile:
	nsys profile --stats=true ${PROGRAM}

mg.o:		mg.f globals.h npbparams.h
	${FCOMPILE} mg.f

clean:
	- rm -f *.o *~ 
	- rm -f npbparams.h core
	- rm -f report*



