SHELL=/bin/sh
BENCHMARK=lu
BENCHMARKU=LU
VEC=
CLASS=A

F77 = nvfortran
FLINK   = $(F77)
F_LIB  =
F_INC =
FFLAGS  = -O3 -acc -gpu=cc89 -Minfo=accel
FLINKFLAGS = -O3 -acc -gpu=cc89
CC = nvc
CLINK   = $(CC)
C_LIB  =
C_INC =
CFLAGS  = -O3
CLINKFLAGS = -O3
UCC     = cc
BINDIR  = ../bin
RAND   = randi8
WTIME  = wtime.c

OBJS = lu.o read_input.o \
       domain.o setcoeff.o setbv.o exact.o setiv.o \
       erhs.o ssor$(VEC).o rhs$(VEC).o l2norm.o \
       jacld.o blts$(VEC).o jacu.o buts$(VEC).o error.o \
       pintgr.o verify.o ${COMMON}/print_results.o \
       ${COMMON}/timers.o ${COMMON}/wtime.o

BINDIR=.
PROGRAM  = $(BINDIR)/$(BENCHMARK).$(CLASS).x
FCOMPILE = $(F77) -c $(F_INC) $(FFLAGS)
CCOMPILE = $(CC)  -c $(C_INC) $(CFLAGS)
CCOMPILE_pp = $(CC_pp)  -c $(C_INC_pp) $(CFLAGS_pp)

default:: ${PROGRAM}

COMMON=.
${COMMON}/${RAND}.o: ${COMMON}/${RAND}.f
	cd ${COMMON}; ${FCOMPILE} ${RAND}.f

${COMMON}/print_results.o: ${COMMON}/print_results.f
	cd ${COMMON}; ${FCOMPILE} print_results.f

${COMMON}/c_print_results.o: ${COMMON}/c_print_results.c
	cd ${COMMON}; ${CCOMPILE} c_print_results.c

${COMMON}/timers.o: ${COMMON}/timers.f
	cd ${COMMON}; ${FCOMPILE} timers.f

${COMMON}/c_timers.o: ${COMMON}/c_timers.c
	cd ${COMMON}; ${CCOMPILE} c_timers.c

${COMMON}/wtime.o: ${COMMON}/${WTIME}
	cd ${COMMON}; ${CCOMPILE} ${MACHINE} -o wtime.o ${COMMON}/${WTIME}
${BENCHMARK}:  default
${BENCHMARKU}: default

# npbparams.h is included by applu.incl
# The following rule should do the trick but many make programs (not gmake)
# will do the wrong thing and rebuild the world every time (because the
# mod time on header.h is not changed. One solution would be to 
# touch header.h but this might cause confusion if someone has
# accidentally deleted it. Instead, make the dependency on npbparams.h
# explicit in all the lines below (even though dependence is indirect). 

# applu.incl: npbparams.h

build: $(OBJS)
	@echo "Building NPB LU..."
	${FLINK} ${FLINKFLAGS} -o ${PROGRAM} ${OBJS} ${F_LIB}

run:
	@echo "Running NPB LU..."
	${PROGRAM}

# System information
sysinfo:
	@echo "System Information:"
	@echo "  Hostname: $$(hostname)"
	@if command -v lscpu >/dev/null 2>&1; then \
		lscpu; \
	fi

.f.o :
	${FCOMPILE} $<

lu.o:		lu.f applu.incl npbparams.h
blts$(VEC).o:	blts$(VEC).f
buts$(VEC).o:	buts$(VEC).f	
erhs.o:		erhs.f applu.incl npbparams.h
error.o:	error.f applu.incl npbparams.h
exact.o:	exact.f applu.incl npbparams.h
jacld.o:	jacld.f applu.incl npbparams.h
jacu.o:		jacu.f applu.incl npbparams.h
l2norm.o:	l2norm.f
pintgr.o:	pintgr.f applu.incl npbparams.h
read_input.o:	read_input.f applu.incl npbparams.h
rhs$(VEC).o:	rhs$(VEC).f applu.incl npbparams.h
setbv.o:	setbv.f applu.incl npbparams.h
setiv.o:	setiv.f applu.incl npbparams.h
setcoeff.o:	setcoeff.f applu.incl npbparams.h
ssor$(VEC).o:	ssor$(VEC).f applu.incl npbparams.h
domain.o:	domain.f applu.incl npbparams.h
verify.o:	verify.f applu.incl npbparams.h

clean:
	- /bin/rm -f *.o *~ $(PROGRAM)
