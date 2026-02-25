# MG Benchmark Optimization Plan

## Codebase Overview

### Project Structure
- **Main source file**: `mg.f` (~1380 lines of Fortran 77 code)
- **Header files**:
  - `globals.h` - defines common blocks, parameters, and array dimensions
  - `npbparams.h` - generated during build, contains problem size parameters
- **Build system**:
  - `Makefile` - local makefile for MG benchmark
  - `../config/make.def` - global configuration with compiler flags
  - `../sys/make.common` - common build rules

### Benchmark Description
The MG (Multi-Grid) benchmark is a simplified multigrid solver that:
- Solves a 3D potential field problem using V-cycle multigrid method
- Uses a constant coefficient equation on a uniform cubical grid
- Implements restriction and prolongation operators
- Applies smoothing iterations at each grid level

### Problem Classes
- **Class S**: 32³ grid, 4 iterations
- **Class W**: 128³ grid, 4 iterations
- **Class A**: 256³ grid, 4 iterations (default for testing)
- **Class B**: 256³ grid, 20 iterations
- **Class C**: 512³ grid, 20 iterations
- **Class D**: 1024³ grid, 50 iterations
- **Class E**: 2048³ grid, 50 iterations

## System Configuration

### Job Information
- **JOBID**: 139378
- **System**: RCCS cluster with AI-L40S GPUs
- **Compiler**: nvfortran (NVIDIA HPC SDK)
- **Current flags**: `-acc -Minfo=accel -mcmodel=medium`

### Command Templates
All commands must use srun with the allocated job:
```bash
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && {command}'
```

## Key Computational Subroutines

Based on code analysis, the following subroutines are the computational hotspots:

### 1. **psinv** (lines 512-577)
- **Purpose**: Applies approximate inverse smoother: u = u + Cr
- **Complexity**: 15A + 4M per result (13A + 3M with c(3)=0)
- **Loop structure**: Triple nested loop (i3, i2, i1)
  - Outer: `i3=2,n3-1`
  - Middle: `i2=2,n2-1`
  - Inner: Two loops over i1 (temp arrays, then update)
- **Arrays**: u(n1,n2,n3), r(n1,n2,n3), temporary r1(m), r2(m)
- **Parallelization potential**: HIGH - independent 3D stencil computation

### 2. **resid** (lines 582-647)
- **Purpose**: Computes residual: r = v - Au
- **Complexity**: 15A + 4M per result (12A + 3M with a(1)=0)
- **Loop structure**: Triple nested loop (i3, i2, i1)
  - Same pattern as psinv
- **Arrays**: u(n1,n2,n3), v(n1,n2,n3), r(n1,n2,n3), temporary u1(m), u2(m)
- **Parallelization potential**: HIGH - independent 3D stencil computation

### 3. **rprj3** (lines 652-738)
- **Purpose**: Projects residual onto coarser grid (restriction operator)
- **Complexity**: 20A + 4M per result
- **Loop structure**: Triple nested loop (j3, j2, j1)
  - Uses 2:1 coarsening ratio
- **Arrays**: r(m1k,m2k,m3k) → s(m1j,m2j,m3j)
- **Parallelization potential**: HIGH - independent grid coarsening

### 4. **interp** (lines 743-903)
- **Purpose**: Trilinear interpolation from coarse to fine grid (prolongation)
- **Complexity**: 16A + 4M per result
- **Loop structure**: Multiple nested loops with different patterns
  - Main case: i3, i2, i1 loops with 4 separate i1 loops
  - Special cases for n1=3, n2=3, n3=3
- **Arrays**: z(mm1,mm2,mm3) → u(n1,n2,n3)
- **Parallelization potential**: HIGH but complex due to special cases

### 5. **norm2u3** (lines 908-954)
- **Purpose**: Computes L2 norm and uniform norm
- **Loop structure**: Triple nested reduction loop
- **Arrays**: r(n1,n2,n3)
- **Parallelization potential**: HIGH - reduction operation

### 6. **comm3** (lines 988-1028)
- **Purpose**: Handles periodic boundary conditions
- **Loop structure**: Three separate double loops for each dimension
- **Parallelization potential**: MEDIUM - memory copy operations

### 7. **zero3** (lines 1355-1376)
- **Purpose**: Initialize 3D array to zero
- **Loop structure**: Triple nested loop
- **Parallelization potential**: HIGH - trivial parallelism

### 8. **zran3** (lines 1034-1206)
- **Purpose**: Initialize random values
- **Complexity**: Complex with random number generation
- **Parallelization potential**: LOW - sequential random number generation

## Data Structures

### Main Arrays (from globals.h)
- **nv**: Size of rhs array = one*(2+2^ndim1)*(2+2^ndim2)*(2+2^ndim3)
- **nr**: Size of residual array = ((nv+nm²+5*nm+7*lm+6)/7)*8
- **nm**: Actual dimension including ghost cells = 2+2^lm
- **Arrays in common block** `/noautom/`: u(nr), v(nv), r(nr)

### Grid Hierarchy
- **lt**: Top level (finest grid)
- **lb**: Bottom level (coarsest grid)
- **m1(k), m2(k), m3(k)**: Grid dimensions at level k
- **ir(k)**: Index offsets for arrays at level k

## Optimization Strategy

### Phase 1: Baseline Profiling
**Status**: NOT STARTED

**Actions**:
1. Build and run baseline version to verify correctness
2. Run with nsys profiler to collect baseline performance data
3. Identify top time-consuming functions
4. Measure CPU-only execution time

**Commands**:
```bash
# Clean
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && make clean'

# Profile baseline
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make profile CLASS=A'
```

**Expected outputs**:
- Baseline FIGURE OF MERIT (time in seconds)
- Function-level timing breakdown
- Hotspot identification

### Phase 2: Initial OpenACC Implementation
**Status**: NOT STARTED

**Priority order** (based on computational complexity and parallelization potential):
1. **psinv** - Most frequently called smoother
2. **resid** - Residual computation
3. **rprj3** - Restriction operator
4. **interp** - Prolongation operator
5. **norm2u3** - Norm computation
6. **zero3** - Array initialization
7. **comm3** - Boundary communication

**Implementation approach**:
- Use `!$acc parallel loop` or `!$acc kernels` for compute loops
- Add `!$acc data` regions for data locality
- Start with simple directives, then optimize data movement
- Use OpenACC skill for template-based directive insertion

### Phase 3: Data Management Optimization
**Status**: NOT STARTED

**Key considerations**:
- Large arrays (u, v, r) are in common block `/noautom/`
- Multi-level grid hierarchy requires careful data placement
- Minimize CPU↔GPU transfers in multigrid V-cycle
- Consider keeping data resident across mg3P calls

**Strategies**:
- Add `!$acc data present()` for arrays already on device
- Use `!$acc update` for selective data transfers
- Profile data transfer overhead

### Phase 4: Iterative Refinement
**Status**: NOT STARTED

**Process**:
1. Add OpenACC directives to one subroutine
2. Rebuild and profile
3. Compare performance vs baseline
4. Analyze GPU utilization and data transfers
5. Adjust directives if needed
6. Move to next subroutine

### Phase 5: Advanced Optimizations
**Status**: NOT STARTED

**Potential optimizations**:
- Loop fusion where beneficial
- Async operations for overlapping compute and transfer
- Collapse clauses for multi-dimensional loops
- Gang/vector clauses for explicit parallelism control

## Profiling Workflow

### Build Commands
```bash
# Clean build
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && make clean'

# Build only (no profiling)
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make build CLASS=A'

# Run only (no profiling)
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make run CLASS=A'

# Build and profile
srun --jobid=139378 bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make profile CLASS=A'
```

### Interpreting Results

**Key metrics to track**:
1. **FIGURE OF MERIT** (primary goal: minimize this time)
2. **Verification status** (must remain "SUCCESSFUL")
3. **L2 Norm** (must match expected value within epsilon)
4. **GPU kernel time** vs **CPU time**
5. **Data transfer time** (HtoD + DtoH)
6. **GPU utilization percentage**

**Profile files generated**:
- `report*.nsys-rep` - Nsight Systems report
- `report*.sqlite` - Profile database
- Console output with function timing (if timeron = .true.)

## Current Status

### Completed
- ✅ Codebase exploration and analysis
- ✅ Build system understanding
- ✅ Identified key computational hotspots
- ✅ Created optimization plan
- ✅ **Phase 1: Baseline profiling** - Identified rprj3 as major hotspot (99.4% GPU time)
- ✅ **Phase 2: OpenACC implementation** - Applied P1-P6 patterns to all computational kernels
- ✅ **Phase 3: Data management** - P4/P5 patterns for minimal CPU-GPU transfers
- ✅ **Phase 4: Verification** - All tests passing with correct results
- ✅ **Phase 5: Performance validation** - 26.75x speedup achieved

### Final Results
- **Execution Time**: 0.08 seconds (down from 2.14 seconds)
- **Speedup**: 26.75x
- **Mop/s**: 47,136.14 (up from 1,818.97)
- **Verification**: ✅ SUCCESSFUL
- **L2 Norm**: 0.2433365309069E-05 (correct value)

See `OPTIMIZATION_RESULTS.md` for detailed analysis.

## Notes and Observations

### Code Characteristics
- **Fortran 77 style**: Fixed-format, implicit typing
- **Array indexing**: 1-based (Fortran convention)
- **Memory layout**: Column-major (Fortran convention)
- **Temporary arrays**: r1(m), r2(m), u1(m), u2(m) in psinv/resid
- **Common blocks**: Large arrays in `/noautom/` to avoid stack allocation

### OpenACC Considerations
- Compiler already configured with `-acc` flag
- `-Minfo=accel` will show accelerator directives compilation info
- Need to verify array shapes and data dependencies
- Watch for temporary array usage patterns

### Performance Targets
- Goal: Maximize speedup (minimize FIGURE OF MERIT)
- Baseline: CPU-only execution time
- Expected: Significant speedup on GPU for compute-intensive kernels
- Monitor: Data transfer overhead should be << compute time

### Questions to Answer via Profiling
1. What is the actual time distribution across subroutines?
2. How many times is each subroutine called?
3. What are the array sizes at different grid levels?
4. Is there a dominant hotspot or are there multiple?
5. What is the current memory footprint?
