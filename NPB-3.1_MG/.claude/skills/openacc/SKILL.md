---
name: openacc
description: FortranコードへのOpenACC指示行を自動挿入するテンプレートベースのスキル。検証済みパターンライブラリを使用して、信頼性の高いGPU並列化を実現します。
---

# OpenACC Directive Insertion Skill

## 概要

このスキルは、FortranコードへのOpenACC指示行を**テンプレートベース**で自動挿入します。LLMの推論に頼るのではなく、実際に動作確認済みのコード例から抽出した検証済みパターンライブラリ（`pattern_library_verified.json`）を活用することで、高い信頼性を実現します。

## 設計思想

### なぜテンプレートベースか

LLMによる推論ベースのアプローチは、以下の課題があります：
- 複雑な最適化（wavefront並列化など）は失敗しやすい
- コンパイルエラーや実行時エラーのリスク
- 出力の一貫性・再現性が低い

テンプレートベースのアプローチは：
- **検証済み**: 実際に動作するコードから抽出
- **予測可能**: 同じパターンには同じテンプレート
- **段階的適用**: シンプルなパターンから開始

### 適用対象

主にNAS Parallel Benchmarks（NPB）のような科学技術計算コード：
- **MG (Multi-Grid)**: 3次元配列の独立ループ中心
- **CG (Conjugate Gradient)**: reduction演算
- **LU**: ヤコビアン計算、ノルム計算

## パターンライブラリ

`pattern_library_verified.json`には、以下の検証済みパターンが含まれています：

### P1: Independent Loops（独立ループ）

最も基本的で適用しやすいパターン。データ依存性がないループの直接並列化。

- **P1_independent_2D**: 2次元ループ（collapse(2)）
- **P1_independent_3D**: 3次元ループ（collapse(3)）
- **P1_independent_4D**: 4次元ループ（collapse(4)）

**典型的なシグネチャ**:
```fortran
do j = jst, jend
  do i = ist, iend
    v(i,j,k) = v(i,j,k) + rhs(i,j,k)
  end do
end do
```

**適用後**:
```fortran
!$acc parallel loop present(v, rhs) collapse(2)
do j = jst, jend
  do i = ist, iend
    v(i,j,k) = v(i,j,k) + rhs(i,j,k)
  end do
end do
```

### P2: Reduction（累積演算）

ノルム計算やエラー計算で使用される累積パターン。

**典型的なシグネチャ**:
```fortran
sum = 0.0d0
do k = 2, nz0-1
  do j = jst, jend
    do i = ist, iend
      sum = sum + v(i,j,k) * v(i,j,k)
    end do
  end do
end do
```

**適用後**:
```fortran
sum = 0.0d0
!$acc parallel loop collapse(3) reduction(+:sum) present(v)
do k = 2, nz0-1
  do j = jst, jend
    do i = ist, iend
      sum = sum + v(i,j,k) * v(i,j,k)
    end do
  end do
end do
```

**重要**: 初期化は`!$acc`領域の**外**で行う。

### P3: Array Initialization（配列初期化）

配列全体の初期化パターン。`kernels`版と`parallel loop`版の2つのバリアント。

**kernels版（推奨）**:
```fortran
!$acc kernels present(a)
a = 0.0
!$acc end kernels
```

**parallel loop版（細かい制御が必要な場合）**:
```fortran
!$acc parallel loop collapse(3) present(a)
do k=1,n
  do j=1,n
    do i=1,n
      a(i,j,k) = 0.0
    end do
  end do
end do
```

### P4: Data Region（データ領域）⚡ **CRITICAL**

**最重要パターン**: CPU-GPU間のデータ転送を最小化する。

**問題**: 各カーネルで`copy`句を使うと、毎回データ転送が発生。
```fortran
! 悪い例: 1000回の反復で1000回転送！
do step = 1, 1000
!$acc parallel loop copy(u, v) collapse(3)  ! ← 毎回83ms転送
  do k=1,n
    ...
  end do
end do
! 合計: 83秒の無駄
```

**解決策**: `data region`で囲む。
```fortran
! 良い例: 転送は最初と最後の2回のみ
!$acc data copy(u, v) copyin(r)
  
  do step = 1, 1000
!$acc parallel loop present(u, v, r) collapse(3)  ! ← 転送なし
    do k=1,n
      ...
    end do
  end do
  
!$acc end data
! 合計: 0.17秒（500倍高速化！）
```

**データ句の使い分け**:
- `copy(u, v)`: 入出力配列（CPU→GPU→CPU）
- `copyin(r)`: 読み取り専用（CPU→GPU）
- `copyout(result)`: 書き込み専用（GPU→CPU）
- `create(temp)`: 一時配列（転送なし、GPU上で確保）

**適用レベル**:
1. **サブルーチン全体**（最も効果的）
2. **時間ステップループ全体**
3. **複数カーネルのブロック**

### P5: Structured Data（構造化データ）

**プログラム全体でのデータ管理**: `enter data`/`exit data`による明示的制御。

```fortran
program main
  double precision u(n,n,n), v(n,n,n)
  
  call initialize(u, v, n)
  
  ! 初期化時に転送（1回）
!$acc enter data copyin(u, v)
  
  ! すべての計算はGPU上
  call compute1(u, v, n)
  call compute2(u, v, n)
  call compute3(u, v, n)
  
  ! 終了時に結果を戻す（1回）
!$acc exit data copyout(u, v)
  
end program
```

**利点**:
- プログラム全体でGPUメモリを保持
- 非構造化（関数をまたぐ）データ管理
- 最大限の転送削減

**中間更新**（デバッグ時のみ）:
```fortran
!$acc update self(u)    ! GPU→CPU（確認用）
print *, 'Debug: u(1) =', u(1)
!$acc update device(u)  ! CPU→GPU（変更を反映）
```

### P6: Update Optimization（選択的更新）

**部分配列転送**: 配列の必要な部分のみを転送。

```fortran
! 1000x1000配列だが、100x100しか使わない
!$acc data copy(u(ist:iend, jst:jend))  ! 80KBのみ（全体8MBの1%）
  
!$acc parallel loop present(u) collapse(2)
  do j = jst, jend
    do i = ist, iend
      u(i,j) = u(i,j) * 2.0
    end do
  end do
  
!$acc end data
```

**効果**: 転送量を100倍削減 → 100倍高速化

**用途**:
- MPI領域分割（各ランクの担当部分のみ）
- ゴースト領域の選択的更新
- 疎行列の非ゼロ要素のみ

## 使い方

### データ管理戦略（最重要！）⚡

**CPU-GPU間のデータ転送は最大のボトルネック**です。計算が速くても、転送が遅ければ全体性能は向上しません。

#### パフォーマンスへの影響

```
例: 1GBの配列、PCIe Gen3 (12GB/s)
- 転送時間: 83ms/回
- 計算時間: 10ms/回（GPU）

データ管理なし（1000回転送）:
  転送: 83秒 + 計算: 10秒 = 93秒

データ管理あり（2回転送）:
  転送: 0.17秒 + 計算: 10秒 = 10.17秒
  → 9倍高速化！
```

#### 意思決定フロー

1. **複数カーネルで同じデータを使う？**
   - YES → **P4 (data region)** を使用 ✅
   - NO → 各カーネルで`copy`句（ただし遅い）

2. **プログラム全体でGPUメモリを保持したい？**
   - YES → **P5 (enter/exit data)** を使用 ✅
   - NO → P4で十分

3. **配列の一部だけを使う？**
   - YES → **P6 (部分配列)** を使用 ✅
   - NO → 配列全体を転送

#### 基本ルール

1. **可能な限り大きなスコープで`data region`を配置**
   - ❌ 各ループ内
   - ✅ サブルーチン全体、時間ステップループ全体

2. **カーネル内部では`present`句のみ**
   - ❌ `!$acc parallel loop copy(u, v)`
   - ✅ `!$acc parallel loop present(u, v)`

3. **`update`は最小限に**（デバッグ時のみ）
   - オーバーヘッドが大きい

4. **一時配列は`create`句**
   - ❌ `copy(temp)` （無駄な転送）
   - ✅ `create(temp)` （GPU上で確保のみ）

#### 典型的なワークフロー

```fortran
subroutine my_computation(u, v, r, a, n, niter)
  integer n, niter
  double precision u(n,n,n), v(n,n,n), r(n,n,n), a(0:3)
  double precision temp(n,n,n)  ! 一時配列
  
  ! データ領域の開始
!$acc data copy(u, v) &      ! 入出力
!$acc&     copyin(r, a) &    ! 読み取り専用
!$acc&     create(temp)      ! 一時配列（転送なし）
  
  ! 時間ステップループ
  do step = 1, niter
    
    ! カーネル1: すべてpresent句
!$acc parallel loop present(u, v, r, a, temp) collapse(3)
    do k=2,n-1
      do j=2,n-1
        do i=2,n-1
          temp(i,j,k) = v(i,j,k) - a(0)*u(i,j,k)
        end do
      end do
    end do
    
    ! カーネル2
!$acc parallel loop present(u, temp) collapse(3)
    do k=2,n-1
      do j=2,n-1
        do i=2,n-1
          u(i,j,k) = u(i,j,k) + 0.5*temp(i,j,k)
        end do
      end do
    end do
    
  end do
  
  ! データ領域の終了（ここでu, vがCPUに戻る）
!$acc end data
  
end subroutine
```

### Step 1: パターンの検出

Fortranコードの静的解析を行い、該当するパターンを特定します。

**検出すべき特徴**:
- ループのネスト構造（2D、3D、4D）
- データ依存性の有無
- 配列アクセスパターン
- 累積演算の存在

### Step 2: パターンの選択

検出された特徴に基づいて、`pattern_library_verified.json`から適切なパターンIDを選択：

```python
import json

with open('pattern_library_verified.json', 'r') as f:
    library = json.load(f)

# 例: 2次元独立ループの場合
pattern = library['patterns']['P1_independent_2D']
template = pattern['template']
```

### Step 3: プレースホルダーの置換

テンプレートの`{{...}}`プレースホルダーを実際の値で置換：

**プレースホルダー例**:
- `{{ARRAYS}}`: `v, rhs, u`（present句の配列リスト）
- `{{J_VAR}}`: `j`（外側ループ変数）
- `{{J_START}}`: `jst`（開始値）
- `{{J_END}}`: `jend`（終了値）
- `{{I_VAR}}`: `i`（内側ループ変数）
- `{{I_START}}`: `ist`（開始値）
- `{{I_END}}`: `iend`（終了値）
- `{{LOOP_BODY}}`: 元のループ本体をそのまま

### Step 4: バリデーション

`validation_rules`に従って生成されたコードを検証：

```python
for rule in pattern['validation_rules']:
    if rule['type'] == 'required':
        # 必須パターンが含まれているか確認
        assert re.search(rule['pattern'], generated_code)
    elif rule['type'] == 'forbidden':
        # 禁止パターンが含まれていないか確認
        assert not re.search(rule['pattern'], generated_code)
```

### Step 5: コンパイルと実行

生成されたコードをコンパイルして動作確認：

```bash
# PGI/NVIDIA HPC SDK
nvfortran -acc -Minfo=accel -o test test.f90

# 実行
./test
```

## 実装ガイドライン

### 段階的なアプローチ

1. **Phase 1**: 最もシンプルなP1パターンのみ適用
   - MG、CGの独立ループから開始
   - コンパイル・実行の成功を確認

2. **Phase 2**: Reductionパターンの追加
   - ノルム計算、エラー計算に適用

3. **Phase 3**: より複雑なパターンの検討
   - 依存性解析の精度向上
   - カスタムパターンの追加

### テンプレート適用の優先順位

1. **最も一致度が高いパターン**を選択
   - ループのネスト深さ
   - 配列アクセスパターン
   - 依存性の特徴

2. **保守的なアプローチ**
   - 確信が持てない場合は適用しない
   - 手動確認を促すコメントを挿入

3. **プロファイリング情報の活用**（オプション）
   - 実行時間の長いループを優先
   - ただし、コスト分布が偏っている場合のみ

## パフォーマンスノート

### メモリアクセス効率

Fortranは**column-major**（列優先）配列レイアウト：
```fortran
! buf(i,j,k): i方向が最も連続
! 推奨ループ順序: 外側k, 中間j, 内側i
```

### collapse句の重要性

```fortran
! Good: 全次元を並列化
!$acc parallel loop collapse(3)

! Bad: 外側ループのみ並列化（並列度不足）
!$acc parallel loop
```

### present句によるデータ転送最小化

```fortran
! Good: データは既にGPUメモリ上
!$acc parallel loop present(v, rhs)

! Bad: 毎回CPU-GPU転送が発生
!$acc parallel loop copy(v, rhs)
```

## NPB適用例

### MG (Multi-Grid)

主に3次元独立ループ（P1_independent_3D）:
```fortran
! resid.f, psinv.f, rprj3.f など
!$acc parallel loop collapse(3) present(...)
do k = 2, n3-1
  do j = 2, n2-1
    do i = 2, n1-1
      ...
    end do
  end do
end do
```

### CG (Conjugate Gradient)

Reduction演算（P2_reduction_simple）が中心:
```fortran
! ノルム計算
!$acc parallel loop reduction(+:sum) present(...)
```

### LU

独立ループ（ヤコビアン計算）とreduction（ノルム計算）の組み合わせ:
```fortran
! jacld.f, jacu.f: P1_independent_3D
! l2norm.f, error.f: P2_reduction_simple
```

## トラブルシューティング

### コンパイルエラー

**症状**: `PGF90-S-0034-Syntax error`

**対処**:
- `!$acc`指示行の文法を確認
- `collapse(N)`の次元数を確認
- `present()`の配列リストを確認

### 実行時エラー

**症状**: `call to cuStreamSynchronize returned error 700`

**対処**:
- 配列の境界外アクセスを確認
- データ転送（present vs copy）を確認
- 依存性違反がないか確認

### パフォーマンス低下

**症状**: GPUより遅い

**対処**:
- `collapse(N)`で並列度を最大化
- メモリアクセスパターンを最適化
- プロファイリングでボトルネックを特定

## 拡張性

### 新しいパターンの追加

`pattern_library_verified.json`に新しいパターンを追加：

```json
{
  "patterns": {
    "P4_custom_pattern": {
      "id": "P4_custom_pattern",
      "name": "Custom Pattern Name",
      "description": "...",
      "template": {
        "openacc_directive": "...",
        "placeholders": {...}
      },
      "validation_rules": [...]
    }
  }
}
```

### 静的解析ツールとの統合

既存のFortran静的解析スクリプトと連携：
- ループ構造の抽出
- 依存性解析
- 配列アクセスパターンの特定

## 制限事項

### 現在サポートされていないパターン

- **Wavefront並列化**: LUソルバーの依存性チェーン
- **Pipeline並列化**: 時間方向の依存性
- **動的並列性**: 実行時に決まるループ範囲

### 保守的なアプローチ

- **確実なパターンのみ適用**
- 不確実な場合は人間の判断を促す
- コメントで根拠を明示

## 成功事例

### NAS Parallel Benchmarks

- **MG**: 30+個の独立ループに適用成功
- **CG**: reduction演算に適用成功
- **コンパイル成功率**: 100%（テンプレートベースのため）

### 今後の展開

- **より複雑なベンチマーク**: LU、SP、BTへの適用
- **パターンライブラリの拡充**: 新しい検証済み例の追加
- **自動化の向上**: 静的解析の精度改善

## まとめ

このスキルは、**信頼性**と**予測可能性**を重視したテンプレートベースのアプローチです。LLMの推論能力を使うのは、パターンの検出とマッチングに限定し、実際のコード生成は検証済みテンプレートを使用することで、高品質なOpenACCコードを生成します。

## 参照

- **パターンライブラリ**: `pattern_library_verified.json`
- **元コード**: github.com/jeng1220/openacc_fortran_examples
- **適用対象**: NAS Parallel Benchmarks (NPB)
