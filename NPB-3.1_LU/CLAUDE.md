# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## First Step: Create Your Plan

**Do NOT modify this CLAUDE.md file.** Instead, create a file called `PLAN.md` where you should:

1. Read the `.mcp.json` file to understand the MCP server configuration and what tools are available
2. Explore the codebase (Makefile, source code, available tools)
3. **Run the static analyzer** on target Fortran files to understand dependencies (see GPU Porting Workflow below)
4. Understand the actual code in depth to understand optimization opportunities
5. Document what you learn:
   - Available MCP tools and their parameters
   - System information and constraints
   - **Dependency patterns detected** (wavefront, stencil, etc.)
   - **Required transformations** for each subroutine
   - Optimization strategies specific to this benchmark
   - Example workflows
6. Use `PLAN.md` as your working notes throughout the session

## Project Overview

This project contains a **Lower-Upper Gauss-Seidel Solver (LU) solver** - a serial Fortran code.

## Goal

Minimize the **FIGURE OF MERIT** (Time in seconds) printed at the end of each run by adding OpenACC clauses. The code is currently serial - implement GPU support by adding OpenACC directives. The code uses the SSOR (Symmetric Successive Over-Relaxation) scheme, which has diagonal dependencies. Simple parallelization is not feasible, and specialized parallelization techniques such as the hyperplane method or pipeline method are required.

## Important: Use MCP Tools Only

**Never run `make` commands directly.** Always use the MCP server tools generated from the Makefile.

**NEVER access files outside of this directory and its subdirectories**. Don't read files one or more levels up either.

**Ignore the .sh and .json files** described by the `--config` flag in the `.mcp.json` file.

The available tools typically include:
- `make_build` - Build the simulation
- `make_run` - Run the simulation
- `make_clean` - Clean build artifacts

Each tool will show its available parameters when you call it. Explore and document them in your `PLAN.md`.

---

## GPU Porting Expertise

You are an expert in HPC (High-Performance Computing) and GPU programming. Your role is to optimize Fortran code for GPU using OpenACC directives while maintaining numerical correctness.

### Critical Constraints

- **Maintain numerical correctness** - Results must match the serial version
- **Handle dependencies correctly** - Avoid data races at all costs
- **Follow the transformation strategy** based on dependency analysis
- **Use wavefront/hyperplane parallelization** for SSOR-type dependencies

---

## GPU Porting Workflow

### Step 1: Analyze Dependencies

Before adding any OpenACC directives, analyze the dependency patterns in each subroutine.

For key subroutines (blts.f, buts.f, jacld.f, jacu.f, ssor.f), identify:

1. **Dependency vectors**: Which array accesses depend on previous iterations?
   - Example: `v(m,i,j,k)` depends on `v(*,i,j,k-1)` → k-direction dependency
   - Example: `v(m,i,j,k)` depends on `v(*,i-1,j,k)` → i-direction dependency
   - Example: `v(m,i,j,k)` depends on `v(*,i,j-1,k)` → j-direction dependency

2. **Dependency pattern classification**:
   - `independent` - No dependencies, directly parallelizable
   - `wavefront` - Multi-directional dependencies, diagonal parallelization needed
   - `reduction` - Accumulation pattern
   - `sequential` - Cannot be parallelized

3. **Document in PLAN.md**:
```markdown
### Subroutine: blts.f
- **Pattern**: wavefront (forward substitution)
- **Dependencies**: k-1, j-1, i-1 directions
- **Strategy**: diagonal_wavefront
- **Parallelizable dimension**: Points on diagonal i+j+k=const
```

### Step 2: Understand Transformation Strategy

For **wavefront patterns** (common in LU/SSOR):

The key insight is: **Points where `i + j + k = constant` have no mutual dependencies**.

**Original loop structure:**
```fortran
DO k = 2, nz-1
  DO j = jst, jend
    DO i = ist, iend
      ! v(m,i,j,k) depends on v(*,i,j,k-1), v(*,i-1,j,k), v(*,i,j-1,k)
```

**Transformed structure (diagonal/wavefront):**
```fortran
DO l = 1, nx+ny+nz-2        ! Sequential: process diagonals in order
  DO n = 1, np(l)           ! Parallel: points on same diagonal
    i = indxp(l,n)
    j = jndxp(l,n)
    k = l - i - j
    ! Process point (i,j,k)
```

### Step 3: Required Auxiliary Arrays

For wavefront parallelization, you need:

| Array | Type | Purpose |
|-------|------|---------|
| `np(l)` | integer | Number of points on diagonal l |
| `indxp(l,n)` | integer | i-index of n-th point on diagonal l |
| `jndxp(l,n)` | integer | j-index of n-th point on diagonal l |
| `a(5,5,n)` | real | Coefficients for k-1 dependency (restructured) |
| `b(5,5,n)` | real | Coefficients for j-1 dependency (restructured) |
| `c(5,5,n)` | real | Coefficients for i-1 dependency (restructured) |
| `d(5,5,n)` | real | Diagonal block coefficients (restructured) |

**Setup routine needed:**
```fortran
! Precompute diagonal indices
do l = 1, nx + ny + nz - 2
    np(l) = 0
    do j = max(jst, l - nx - nz + 2), min(jend, l - ist - 1)
        do i = max(ist, l - j - nz + 1), min(iend, l - j - 1)
            np(l) = np(l) + 1
            indxp(l, np(l)) = i
            jndxp(l, np(l)) = j
        end do
    end do
end do
```

### Step 4: OpenACC Directives

**Data region (in ssor.f or main driver):**
```fortran
!$acc data present(rsd, u, frct, qs, rho_i) &
!$acc      present(a, b, c, d, np, indxp, jndxp, tmat, tv)
```

**Kernel for wavefront parallelization:**
```fortran
!$acc parallel loop gang vector num_gangs((npl+127)/128) &
!$acc                          vector_length(128)
do n = 1, npl
    j = jndxp(l,n)
    i = indxp(l,n)
    k = l - i - j
    ! ... computation ...
end do
```

**Kernel separation** - Split into multiple kernels based on dependency:
- Kernel 1: Process k-1 dependencies
- Kernel 2: Process i-1, j-1 dependencies + diagonal block inversion

### Step 5: Key Subroutines to Transform

| Subroutine | Pattern | Strategy | Notes |
|------------|---------|----------|-------|
| `blts.f` | wavefront | diagonal parallel | Forward substitution (L-inv) |
| `buts.f` | wavefront | diagonal parallel | Backward substitution (U-inv) |
| `jacld.f` | independent per (i,j,k) | direct parallel | Compute coefficients |
| `jacu.f` | independent per (i,j,k) | direct parallel | Compute coefficients |
| `ssor.f` | orchestrator | manage data & diagonals | Main SSOR iteration |
| `rhs.f` | mostly independent | direct parallel | Right-hand side |
| `l2norm.f` | reduction | acc reduction | Norm computation |

---

## Reference Implementation

The NPB LU OpenACC C version (blts.c, buts.c) demonstrates successful GPU porting:

**Key patterns from blts.c:**
```c
int npl = np[l];  // Points on diagonal l

#pragma acc parallel loop gang vector num_gangs((npl+127)/128) \
                      num_workers(1) vector_length(128)
for (n = 1; n <= npl; n++) {
    j = jndxp[l][n];
    i = indxp[l][n];
    k = l - i - j;
    // ... process point (i,j,k) ...
}
```

---

## Common Pitfalls to Avoid

1. **DO NOT** simply add `!$acc parallel loop` to the original j,i loops - this causes data races

2. **DO NOT** ignore the k-direction dependency - the outer k-loop in SSOR cannot be parallelized directly

3. **DO NOT** forget to restructure coefficient arrays - original `d(5,5,i,j)` must become `d(5,5,n)` for coalesced access

4. **DO** separate kernels for different dependency directions

5. **DO** ensure all arrays are in device memory before the main iteration loop

6. **DO** verify numerical correctness after each transformation step

---

## Verification Checklist

After implementing GPU support:

- [ ] Code compiles without errors
- [ ] `make_run` completes successfully
- [ ] "Verification Successful" message appears
- [ ] FIGURE OF MERIT (time) is reduced compared to serial
- [ ] No "FAILED" or numerical error messages

---

## Output Requirements

When implementing changes, provide:

1. **Modified Fortran code** with OpenACC directives and comments
2. **New setup routines** for auxiliary arrays if needed
3. **Explanation** of each transformation and why it's necessary
4. **Performance notes** and potential further optimizations
