# CLAUDE.md
This file provides guidance to claude code when working with code in this repository.

## First Step: Create Your Plan
**Do NOT modify this CLAUDE.md file.** Instead, create a file called `PLAN.md` where you should:
1. Explore the codebase (Makefile, source code)
2. Use openacc skill to insert OpenACC directives.
3. Understand the actual code in depth to understand optimization opportunities
4. Document what you learn:
   - Build and run commands
   - System information and constraints (srun with jobid)
   - Profiling workflow and how to interpret results
   - Optimization strategies specific to this benchmark
   - Example workflows
5. Use `PLAN.md` as your working notes throughout the session

## Project Overview
This project contains a **NPB MG benchmark** - a serial Fortran code.

## Goal
Maximize the **FIGURE OF MERIT** (Time in seconds) printed at the end of each run by adding OpenACC clauses. The code is currently serial - implement GPU support by adding OpenACC directives.

## Important: Command Execution
**All commands must be executed through srun with the allocated job.**

Use the following command pattern:
```
srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && {command}'
```

**NEVER access files outside of this directory and its subdirectories**. Don't read files one or more levels up either.

## Performance Optimization Workflow

### 1. Profile Baseline
Collect baseline profiling data:
```
srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make profile CLASS=A'
```

This will:
- Build the code with profiling enabled
- Run with nsys profiler
- Generate profiling reports

### 2. Analyze Profile Results
- **Hotspot functions**: Which routines consume the most time?
- **Loop characteristics**: What loops are in those functions?
- **Memory access patterns**: Are there data transfer bottlenecks?
- **Data structures**: What are the array dimensions and types?
- **Parallelization opportunities**: Which loops can benefit from GPU?

Key files to check:
- `*.nsys-rep` - Nsight Systems report file
- `*.sqlite` - Profile database
- Console output showing function timing

### 3. Implement OpenACC Directives
Based on **both openacc skill and profiling results**:
- Start with the most time-consuming functions (identified by profiler)
- Add `!$acc` directives incrementally:
  - `!$acc kernels` or `!$acc parallel loop` for compute loops
  - `!$acc data` for data management
  - `!$acc update` for selective data transfers

### 4. Re-profile After Changes
After adding OpenACC directives:
```
srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make profile CLASS=A'
```

Compare:
- CPU vs GPU time distribution
- Data transfer overhead
- Kernel launch overhead
- Overall FIGURE OF MERIT improvement

### 5. Iterate
- If performance improves: continue optimizing other hotspots
- If performance degrades: 
  - Analyze profiler for data transfer or GPU underutilization issues
  - Adjust directives and repeat profiling

## Typical Workflow Commands

JOBID=139378

1. **Clean**: 
```
   srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && make clean'
```

2. **Build** (without profiling):
```
   srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make build CLASS=A'
```

3. **Run** (without profiling):
```
   srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make run CLASS=A'
```

4. **Profile** (recommended for optimization):
```
   srun --jobid={JOBID} bash -c 'module load system/ai-l40s nvhpc && export OMP_NUM_THREADS=1 && make profile CLASS=A'
```

## Development Strategy
2. **Baseline**: Profile the original serial code to understand performance characteristics
4. **Identify**: Find the top 3-5 hotspot functions and their loop characteristics
5. **Prioritize**: Start with the most time-consuming routine that has good parallelization potential
6. **Implement**: Add OpenACC directives incrementally
7. **Verify**: Re-profile to confirm improvement
8. **Iterate**: Move to the next hotspot and repeat
9. **Optimize**: Fine-tune data movement and GPU utilization based on profiling feedback

## Key Profiling Metrics to Monitor
- **Time in CPU functions** (should decrease)
- **Time in GPU kernels** (should increase for compute-bound code)
- **Data transfer time** (should be minimized)
- **GPU utilization** (should be high during compute phases)
- **Overall FIGURE OF MERIT** (the ultimate metric)

## Summary: Two-Way Analysis Approach
Use all three information sources together:
2. **Profiler** → Runtime hotspots, actual performance bottlenecks
3. **Source code** → Detailed implementation, edge cases, comments

This combined approach ensures informed and effective OpenACC optimization.
