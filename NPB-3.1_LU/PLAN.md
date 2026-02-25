# NPB LU GPU Porting Plan

## MCP Tools Available

Based on `.mcp.json` and `Makefile`, the following MCP tools are available:

| Tool | Purpose | Notes |
|------|---------|-------|
| `mcp__make-mcp__make_default` | Build the executable | Calls `make default` |
| `mcp__make-mcp__make_build` | Build object files | Calls `make build` |
| `mcp__make-mcp__make_run` | Run the benchmark | Calls `make run` |
| `mcp__make-mcp__make_sysinfo` | Display system info | Useful for documentation |
| `mcp__make-mcp__make_clean` | Clean build artifacts | Calls `make clean` |

**Important**: ALWAYS use these MCP tools. NEVER run `make` commands directly via Bash.

## System Information

- **Compiler**: nvfortran (NVIDIA Fortran compiler)
- **Compilation flags**: `-O3 -acc -gpu=cc89 -Minfo=accel`
- **GPU target**: Compute Capability 8.9
- **Benchmark**: LU (Lower-Upper Gauss-Seidel Solver)
- **Class**: A
- **Grid size**: 64x64x64 (from npbparams.h: isiz1=64, isiz2=64, isiz3=64)
- **Iterations**: 250 (itmax_default=250)

## Codebase Structure

### Main Files

| File | Purpose | OpenACC Needed? |
|------|---------|-----------------|
| `lu.f` | Main driver program | No (orchestration only) |
| `ssor.f` | SSOR iteration orchestrator | Yes (data management) |
| `blts.f` | Lower triangular solve (L-inv) | **YES - Critical** |
| `buts.f` | Upper triangular solve (U-inv) | **YES - Critical** |
| `jacld.f` | Compute lower Jacobian | Yes (parallelizable) |
| `jacu.f` | Compute upper Jacobian | Yes (parallelizable) |
| `rhs.f` | Right-hand side computation | Yes (mostly parallel) |
| `l2norm.f` | L2 norm computation | Yes (reduction) |
| `error.f`, `pintgr.f`, etc. | Setup/verification | Low priority |

### Key Data Structures

From `applu.incl`:

```fortran
double precision u(5,isiz1/2*2+1,isiz2/2*2+1,isiz3)       ! Solution
double precision rsd(5,isiz1/2*2+1,isiz2/2*2+1,isiz3)    ! Residual
double precision frct(5,isiz1/2*2+1,isiz2/2*2+1,isiz3)   ! Forcing term
double precision a(5,5,isiz1/2*2+1,isiz2)                ! k-direction Jacobian
double precision b(5,5,isiz1/2*2+1,isiz2)                ! j-direction Jacobian
double precision c(5,5,isiz1/2*2+1,isiz2)                ! i-direction Jacobian
double precision d(5,5,isiz1/2*2+1,isiz2)                ! Diagonal block
double precision qs(isiz1/2*2+1,isiz2/2*2+1,isiz3)       ! Speed squared
double precision rho_i(isiz1/2*2+1,isiz2/2*2+1,isiz3)    ! 1/rho
```

Note: Arrays are padded for cache alignment.

## Dependency Analysis

### Subroutine: blts.f (Lower Triangular Solve)

**Pattern**: Wavefront (forward substitution)

**Dependencies identified**:
- Line 59-63: `v(m,i,j,k)` reads from `v(*,i,j,k-1)` (k-1 dependency)
- Line 75-84: `v(m,i,j,k)` reads from `v(*,i-1,j,k)` and `v(*,i,j-1,k)` (i-1, j-1 dependencies)
- Lines 54-67: First loop processes k-direction dependency
- Lines 70-245: Second loop processes i,j dependencies and diagonal block inversion

**Dependency vectors**: (-1,0,0), (0,-1,0), (0,0,-1)

**Classification**: **Wavefront (3D forward diagonal)**

**Strategy**: Diagonal/hyperplane parallelization
- Points where `i + j + k = constant` can be computed in parallel
- Sequential over diagonal levels `l = i + j + k`
- Parallel within each diagonal

**Required transformation**:
1. Precompute diagonal indices: `np(l)`, `indxp(l,n)`, `jndxp(l,n)`
2. Restructure coefficient arrays for coalesced access
3. Split into kernels: k-dependency kernel, then i,j+diagonal kernel

---

### Subroutine: buts.f (Upper Triangular Solve)

**Pattern**: Wavefront (backward substitution)

**Dependencies identified**:
- Line 59-63: `tv(m,i,j)` reads from `v(*,i,j,k+1)` (k+1 dependency)
- Line 73-82: `tv(m,i,j)` reads from `v(*,i+1,j,k)` and `v(*,i,j+1,k)` (i+1, j+1 dependencies)
- Lines 55-66: First loop processes k+1 dependency
- Lines 69-245: Second loop processes i,j dependencies and diagonal block inversion

**Dependency vectors**: (+1,0,0), (0,+1,0), (0,0,+1)

**Classification**: **Wavefront (3D backward diagonal)**

**Strategy**: Similar to blts but in reverse order
- Points where `i + j + k = constant` can be computed in parallel
- Sequential over diagonal levels in descending order
- Parallel within each diagonal

**Required transformation**: Same as blts but with reverse traversal

---

### Subroutine: jacld.f (Lower Jacobian Computation)

**Pattern**: Independent per point

**Dependencies identified**:
- Lines 45-126: Compute diagonal block `d(m,n,i,j)` using `u(*,i,j,k)`, `rho_i(i,j,k)`, `qs(i,j,k)` - no write dependency
- Lines 131-199: Compute `a(m,n,i,j)` using values from `u(*,i,j,k-1)`, `rho_i(i,j,k-1)`, `qs(i,j,k-1)` - READ ONLY
- Lines 204-274: Compute `b(m,n,i,j)` using values from `u(*,i,j-1,k)` - READ ONLY
- Lines 279-350: Compute `c(m,n,i,j)` using values from `u(*,i-1,j,k)` - READ ONLY

**Classification**: **Independent** - no write conflicts, only reads from neighbors

**Strategy**: Direct parallelization with `!$acc parallel loop collapse(2)`
- Outer loops: `j = jst, jend` and `i = ist, iend`
- All coefficient computations are independent

---

### Subroutine: jacu.f (Upper Jacobian Computation)

**Pattern**: Independent per point

**Dependencies identified**:
- Lines 45-126: Diagonal block (same as jacld)
- Lines 131-202: Reads from `u(*,i+1,j,k)` - READ ONLY
- Lines 207-277: Reads from `u(*,i,j+1,k)` - READ ONLY
- Lines 282-350: Reads from `u(*,i,j,k+1)` - READ ONLY

**Classification**: **Independent** - no write conflicts

**Strategy**: Direct parallelization with `!$acc parallel loop collapse(2)`

---

### Subroutine: l2norm.f (L2 Norm)

**Pattern**: Reduction

**Dependencies identified**:
- Lines 38-40: Initialize `sum(m) = 0`
- Lines 42-50: `sum(m) = sum(m) + v(m,i,j,k) * v(m,i,j,k)` - accumulation
- Lines 52-54: Normalize `sum(m)`

**Classification**: **Reduction pattern**

**Strategy**: Use `!$acc parallel loop reduction(+:sum)`
- Collapse k,j,i loops
- Use reduction clause for sum array

---

### Subroutine: rhs.f (Right-Hand Side)

**Pattern**: Mostly independent, some stencil reads

**Dependencies identified** (first 100 lines):
- Lines 35-49: Initialize rsd, rho_i, qs - independent
- Lines 56-76: Flux computation and update - reads from neighbors but writes to own point
- More analysis needed for full file

**Classification**: **Mostly independent** with stencil patterns

**Strategy**: Direct parallelization for most loops, check for any race conditions

---

### Subroutine: ssor.f (SSOR Orchestrator)

**Pattern**: Main iteration loop

**Key structure** (from lines 86-227):
```fortran
do istep = 1, niter
    ! Scale rsd by dt (lines 104-113)
    do k = 2, nz - 1
        ! Compute lower Jacobian and solve (lines 115-135)
        call jacld(k)
        call blts(...)
    end do

    do k = nz - 1, 2, -1
        ! Compute upper Jacobian and solve (lines 137-157)
        call jacu(k)
        call buts(...)
    end do

    ! Update u (lines 164-174)
    ! Compute norms (lines 179-210)
    ! Compute rhs (line 195)
end do
```

**Strategy**:
- Add `!$acc data` region to keep all arrays on GPU
- k-loops are inherently sequential (SSOR algorithm requirement)
- Parallelize inner operations within each k-level

---

## Required Transformations

### 1. Data Management (ssor.f)

Add OpenACC data region at the beginning of SSOR iteration:

```fortran
!$acc data present(u, rsd, frct, qs, rho_i) &
!$acc      create(a, b, c, d) &
!$acc      copyin(dt, omega, nx, ny, nz, ist, iend, jst, jend)
```

### 2. Wavefront Setup for blts/buts

**New arrays needed** (add to applu.incl):
```fortran
integer, parameter :: maxdiag = 3*isiz1  ! Upper bound on diagonals
integer np(maxdiag)                      ! Number of points on diagonal l
integer indxp(maxdiag, isiz1*isiz2)      ! i-index of n-th point on diagonal l
integer jndxp(maxdiag, isiz1*isiz2)      ! j-index of n-th point on diagonal l
```

**Setup routine** (new subroutine or in ssor.f before iteration):
```fortran
subroutine setup_diagonals()
    implicit none
    include 'applu.incl'
    integer l, i, j, ndiag

    ndiag = nx + ny + nz - 2
    do l = 1, ndiag
        np(l) = 0
        do j = max(jst, l - nx - nz + 2), min(jend, l - ist - 1)
            do i = max(ist, l - j - nz + 1), min(iend, l - j - 1)
                np(l) = np(l) + 1
                indxp(l, np(l)) = i
                jndxp(l, np(l)) = j
            end do
        end do
    end do

    !$acc enter data copyin(np, indxp, jndxp)
end subroutine
```

### 3. Restructured blts.f

**Key changes**:
1. Call setup_diagonals() once before iteration
2. Replace j,i loops with diagonal+point loops
3. Separate k-dependency kernel from i,j-dependency kernel
4. Add OpenACC directives for parallel execution within diagonal

Pseudo-code:
```fortran
! Kernel 1: Process k-1 dependency
do l = 1, ndiag
    npl = np(l)
    !$acc parallel loop gang vector
    do n = 1, npl
        j = jndxp(l,n)
        i = indxp(l,n)
        k = l - i - j
        ! Process v(m,i,j,k) using v(*,i,j,k-1)
    end do
end do

! Kernel 2: Process i-1, j-1 dependencies + diagonal solve
do l = 1, ndiag
    npl = np(l)
    !$acc parallel loop gang vector
    do n = 1, npl
        j = jndxp(l,n)
        i = indxp(l,n)
        k = l - i - j
        ! Process i-1, j-1 dependencies
        ! Diagonal block inversion (tmat, tv)
        ! Update v(m,i,j,k)
    end do
end do
```

### 4. Restructured buts.f

Similar to blts but in reverse order (descending diagonals).

### 5. Direct Parallelization

**jacld.f, jacu.f**:
```fortran
!$acc parallel loop collapse(2) present(u, rho_i, qs, a, b, c, d)
do j = jst, jend
    do i = ist, iend
        ! Original computation
    end do
end do
```

**l2norm.f**:
```fortran
!$acc parallel loop collapse(3) reduction(+:sum) present(v)
do k = 2, nz0-1
    do j = jst, jend
        do i = ist, iend
            do m = 1, 5
                sum(m) = sum(m) + v(m,i,j,k) * v(m,i,j,k)
            end do
        end do
    end do
end do
```

## Implementation Priority

1. **Phase 1**: Data management
   - Add `!$acc data` region in ssor.f
   - Ensure all major arrays on GPU

2. **Phase 2**: Simple parallelization (quick wins)
   - jacld.f - direct parallel
   - jacu.f - direct parallel
   - l2norm.f - reduction
   - rhs.f - direct parallel (verify no race conditions)

3. **Phase 3**: Wavefront parallelization (most challenging)
   - Implement setup_diagonals()
   - Transform blts.f
   - Transform buts.f

4. **Phase 4**: Testing and verification
   - Build and run after each phase
   - Verify "Verification Successful"
   - Monitor FIGURE OF MERIT (should decrease = faster)

## Performance Considerations

1. **Memory coalescing**: Restructure a,b,c,d arrays from (5,5,i,j) to (5,5,n) for diagonal access
2. **Gang/vector sizing**: Use `num_gangs((npl+127)/128) vector_length(128)` for wavefront kernels
3. **Kernel fusion**: Consider merging small kernels to reduce launch overhead
4. **Asynchronous execution**: Consider using `!$acc async` for independent operations

## Verification Checklist

- [ ] Code compiles without errors
- [ ] `make_run` completes successfully
- [ ] "Verification Successful" message appears
- [ ] FIGURE OF MERIT (time in seconds) is reduced compared to serial
- [ ] No "FAILED" or numerical error messages
- [ ] All arrays properly managed (present/copyin/copyout)

## Notes

- The k-loop in ssor.f MUST remain sequential (SSOR algorithm requirement)
- The diagonal wavefront parallelization is the key to performance
- Test incrementally after each transformation
- Use `-Minfo=accel` to verify GPU kernel generation
- Watch for "host code" warnings - means code didn't go to GPU

## Reference

See CLAUDE.md for detailed GPU porting strategy and reference implementations.
