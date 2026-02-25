# OpenACC Directive Insertion Skill

FortranコードへのOpenACC指示行を自動挿入するテンプレートベースのスキル

## 📁 ファイル構成

```
/mnt/skills/user/openacc/
├── SKILL.md                          # スキルのメインドキュメント
├── pattern_library_verified.json    # 検証済みパターンライブラリ
├── README.md                         # このファイル
├── evals/
│   ├── evals.json                   # 評価ケースの定義
│   └── files/                       # 評価用ファイル
└── scripts/
    └── pattern_matcher.py           # パターンマッチングの実装例
```

## 🚀 クイックスタート

### 1. Skillを使った対話

Claudeとの対話で、このスキルを自動的に参照します：

```
ユーザー: 以下のFortranコードにOpenACC指示行を挿入してください。

do j = jst, jend
  do i = ist, iend
    v(i,j,k) = v(i,j,k) + rhs(i,j,k)
  end do
end do
```

Claudeは自動的に：
1. `SKILL.md`を参照
2. `pattern_library_verified.json`からP1_independent_2Dパターンを選択
3. テンプレートを適用して結果を返す

### 2. スクリプトを使った自動化

```bash
cd /mnt/skills/user/openacc/scripts
python3 pattern_matcher.py
```

## 📖 使い方

### パターンライブラリの構造

`pattern_library_verified.json`には以下のパターンが含まれています：

| パターンID | 名前 | 説明 | 検証済み例数 |
|-----------|------|------|-------------|
| P1_independent_2D | Independent 2D Loop | 2次元独立ループ | 2 |
| P1_independent_3D | Independent 3D Loop | 3次元独立ループ | 6 |
| P1_independent_4D | Independent 4D Loop | 4次元独立ループ | 1 |
| P2_reduction_simple | Simple Reduction | 累積演算 | NPBで検証 |
| P3_array_initialization | Array Initialization | 配列初期化 | 7 |

### テンプレートの例

#### P1_independent_2D

```fortran
!$acc parallel loop present({{ARRAYS}}) collapse(2)
do {{J_VAR}}={{J_START}}, {{J_END}}
  do {{I_VAR}}={{I_START}}, {{I_END}}
    {{LOOP_BODY}}
  end do
end do
```

**プレースホルダー**:
- `{{ARRAYS}}`: 配列リスト（例: `v, rhs`）
- `{{J_VAR}}`, `{{J_START}}`, `{{J_END}}`: 外側ループ
- `{{I_VAR}}`, `{{I_START}}`, `{{I_END}}`: 内側ループ
- `{{LOOP_BODY}}`: 元のループ本体

## 🎯 適用例

### Example 1: MG Benchmark (resid.f)

**元のコード**:
```fortran
do k = 2, n3-1
  do j = 2, n2-1
    do i = 2, n1-1
      r(i,j,k) = v(i,j,k) - a(0)*u(i,j,k)
    end do
  end do
end do
```

**適用後**:
```fortran
!$acc parallel loop present(r, v, a, u) collapse(3)
do k = 2, n3-1
  do j = 2, n2-1
    do i = 2, n1-1
      r(i,j,k) = v(i,j,k) - a(0)*u(i,j,k)
    end do
  end do
end do
```

### Example 2: LU Benchmark (l2norm.f)

**元のコード**:
```fortran
sum = 0.0d0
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

**適用後**:
```fortran
sum = 0.0d0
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

## ✅ 評価

評価ケースを実行するには、skill-creatorを使用します：

```
ユーザー: OpenACC skillを評価してください
```

Claudeは自動的に：
1. `evals/evals.json`を読み込み
2. 各評価ケースを実行
3. `expectations`に基づいて評価
4. 結果をレポート

## 🔧 カスタマイズ

### 新しいパターンの追加

1. `pattern_library_verified.json`を編集
2. 新しいパターンを追加：

```json
{
  "P5_custom_pattern": {
    "id": "P5_custom_pattern",
    "name": "My Custom Pattern",
    "description": "...",
    "template": {
      "openacc_directive": "...",
      "placeholders": {...}
    },
    "validation_rules": [...]
  }
}
```

3. `evals/evals.json`に評価ケースを追加

## 📊 パフォーマンスノート

### メモリアクセス最適化

Fortranは**column-major**配列レイアウト：
```fortran
! array(i,j,k): i方向が最も連続
! 推奨: 内側ループがi、外側がk
```

### collapse句の効果

```fortran
! Good: 全次元を並列化（並列度最大）
!$acc parallel loop collapse(3)

! Bad: 外側ループのみ（並列度不足）
!$acc parallel loop
```

### データ転送の最小化

```fortran
! Good: データは既にGPU上
!$acc parallel loop present(v, rhs)

! Bad: 毎回CPU-GPU転送
!$acc parallel loop copy(v, rhs)
```

## 🐛 トラブルシューティング

### コンパイルエラー

```bash
# コンパイラ情報を確認
nvfortran -acc -Minfo=accel -o test test.f90
```

### 実行時エラー

- 配列の境界外アクセスを確認
- データ転送指示（present vs copy）を確認
- 依存性違反がないか確認

## 📚 参考資料

- **元コード**: [github.com/jeng1220/openacc_fortran_examples](https://github.com/jeng1220/openacc_fortran_examples)
- **NPB**: NAS Parallel Benchmarks
- **OpenACC仕様**: [OpenACC.org](https://www.openacc.org)

## 🎓 学習リソース

### 推奨アプローチ

1. **Phase 1**: P1パターン（独立ループ）から開始
   - MGベンチマークで練習
   - コンパイル・実行の成功を確認

2. **Phase 2**: P2パターン（reduction）に進む
   - CGベンチマークで練習
   - ノルム計算で検証

3. **Phase 3**: より複雑なコードへ
   - LUベンチマーク
   - カスタムパターンの作成

## 📝 ライセンス

このスキルは、RIKEN R-CCの研究活動の一環として開発されました。
パターンライブラリの元コードは、それぞれのライセンスに従います。

## 🤝 貢献

新しいパターンの追加や改善提案は歓迎します！

## 📮 お問い合わせ

RIKEN R-CCS 井上晃
