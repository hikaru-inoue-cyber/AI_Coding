#!/usr/bin/env python3
"""
OpenACC Directive Insertion Script

このスクリプトは、pattern_library_verified.jsonを使用して
FortranコードにOpenACC指示行を自動挿入する例を示します。
"""

import json
import re
from typing import Dict, List, Optional, Tuple

class OpenACCPatternMatcher:
    """OpenACCパターンのマッチングとテンプレート適用"""
    
    def __init__(self, pattern_library_path: str):
        """
        Args:
            pattern_library_path: pattern_library_verified.jsonのパス
        """
        with open(pattern_library_path, 'r', encoding='utf-8') as f:
            self.library = json.load(f)
        self.patterns = self.library['patterns']
    
    def detect_loop_structure(self, code: str) -> Dict:
        """
        ループ構造を検出
        
        Returns:
            {
                'nest_depth': int,  # ネスト深さ
                'loops': [          # 各ループの情報
                    {
                        'var': str,      # ループ変数
                        'start': str,    # 開始値
                        'end': str,      # 終了値
                    },
                    ...
                ]
            }
        """
        # 簡略化した実装例
        loop_pattern = r'do\s+(\w+)\s*=\s*([^,]+),\s*(.+?)(?:\s|$)'
        loops = []
        
        for match in re.finditer(loop_pattern, code, re.IGNORECASE):
            loops.append({
                'var': match.group(1),
                'start': match.group(2).strip(),
                'end': match.group(3).strip()
            })
        
        return {
            'nest_depth': len(loops),
            'loops': loops
        }
    
    def extract_arrays(self, code: str) -> List[str]:
        """
        コード中の配列を抽出
        
        Returns:
            配列名のリスト（重複なし）
        """
        # 簡略化: 配列アクセスパターン array(...)
        array_pattern = r'(\w+)\s*\([^)]+\)'
        arrays = set()
        
        for match in re.finditer(array_pattern, code):
            array_name = match.group(1)
            # Fortran組み込み関数を除外
            if array_name.lower() not in ['max', 'min', 'abs', 'sqrt', 'dble']:
                arrays.add(array_name)
        
        return sorted(list(arrays))
    
    def match_pattern(self, code: str) -> Optional[Tuple[str, Dict]]:
        """
        コードに最適なパターンをマッチング
        
        Returns:
            (pattern_id, pattern_dict) または None
        """
        structure = self.detect_loop_structure(code)
        nest_depth = structure['nest_depth']
        
        # 依存性の検出（簡略版: 実際はより詳細な解析が必要）
        has_reduction = 'sum' in code.lower() or 'reduction' in code.lower()
        
        if has_reduction:
            return ('P2_reduction_simple', self.patterns['P2_reduction_simple'])
        elif nest_depth == 2:
            return ('P1_independent_2D', self.patterns['P1_independent_2D'])
        elif nest_depth == 3:
            return ('P1_independent_3D', self.patterns['P1_independent_3D'])
        elif nest_depth == 4:
            return ('P1_independent_4D', self.patterns['P1_independent_4D'])
        
        return None
    
    def fill_template(self, pattern: Dict, code: str) -> str:
        """
        テンプレートのプレースホルダーを実際の値で置換
        
        Args:
            pattern: パターン辞書
            code: 元のFortranコード
            
        Returns:
            OpenACC指示行が挿入されたコード
        """
        template = pattern['template']['openacc_directive']
        structure = self.detect_loop_structure(code)
        arrays = self.extract_arrays(code)
        
        # プレースホルダーの置換
        result = template
        
        # 配列リスト
        if '{{ARRAYS}}' in result:
            result = result.replace('{{ARRAYS}}', ', '.join(arrays))
        
        # ループ変数（2D/3Dの場合）
        loops = structure['loops']
        if len(loops) >= 2:
            # 最内側ループ
            result = result.replace('{{I_VAR}}', loops[-1]['var'])
            result = result.replace('{{I_START}}', loops[-1]['start'])
            result = result.replace('{{I_END}}', loops[-1]['end'])
            
            # 次の外側ループ
            result = result.replace('{{J_VAR}}', loops[-2]['var'])
            result = result.replace('{{J_START}}', loops[-2]['start'])
            result = result.replace('{{J_END}}', loops[-2]['end'])
        
        if len(loops) >= 3:
            # さらに外側ループ
            result = result.replace('{{K_VAR}}', loops[-3]['var'])
            result = result.replace('{{K_START}}', loops[-3]['start'])
            result = result.replace('{{K_END}}', loops[-3]['end'])
        
        # collapse次元数
        collapse_n = min(len(loops), 4)  # 最大4次元
        result = result.replace('{{COLLAPSE_N}}', str(collapse_n))
        
        # Reduction演算子（簡略版）
        if '{{OP}}' in result:
            result = result.replace('{{OP}}', '+')  # デフォルトは加算
        
        # Reduction変数（簡略版）
        if '{{VAR}}' in result:
            # 'sum'を探す
            sum_match = re.search(r'(\w*sum\w*)', code, re.IGNORECASE)
            if sum_match:
                result = result.replace('{{VAR}}', sum_match.group(1))
        
        return result + '\n' + code
    
    def validate(self, pattern: Dict, code: str) -> List[str]:
        """
        生成されたコードを検証
        
        Returns:
            エラーメッセージのリスト（空ならOK）
        """
        errors = []
        
        for rule in pattern.get('validation_rules', []):
            rule_type = rule['type']
            pattern_regex = rule['pattern']
            message = rule['message']
            
            if rule_type == 'required':
                if not re.search(pattern_regex, code, re.IGNORECASE):
                    errors.append(f"Required pattern missing: {message}")
            elif rule_type == 'forbidden':
                if re.search(pattern_regex, code, re.IGNORECASE):
                    errors.append(f"Forbidden pattern found: {message}")
        
        return errors


def main():
    """使用例"""
    
    # パターンライブラリをロード
    matcher = OpenACCPatternMatcher('pattern_library_verified.json')
    
    # テストコード1: 2D独立ループ
    code_2d = """do j = jst, jend
  do i = ist, iend
    v(m,i,j,k) = v(m,i,j,k) + rhs(m,i,j,k)
  end do
end do"""
    
    print("=" * 60)
    print("Test 1: 2D Independent Loop")
    print("=" * 60)
    print("Original code:")
    print(code_2d)
    print()
    
    # パターンマッチング
    pattern_id, pattern = matcher.match_pattern(code_2d)
    print(f"Matched pattern: {pattern_id}")
    print()
    
    # テンプレート適用
    result = matcher.fill_template(pattern, code_2d)
    print("Generated code:")
    print(result)
    print()
    
    # 検証
    errors = matcher.validate(pattern, result)
    if errors:
        print("Validation errors:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("Validation: OK")
    print()
    
    # テストコード2: 3D独立ループ
    code_3d = """do k = 2, n3-1
  do j = 2, n2-1
    do i = 2, n1-1
      r(i,j,k) = v(i,j,k) - a(0)*u(i,j,k)
    end do
  end do
end do"""
    
    print("=" * 60)
    print("Test 2: 3D Independent Loop")
    print("=" * 60)
    print("Original code:")
    print(code_3d)
    print()
    
    pattern_id, pattern = matcher.match_pattern(code_3d)
    print(f"Matched pattern: {pattern_id}")
    print()
    
    result = matcher.fill_template(pattern, code_3d)
    print("Generated code:")
    print(result)
    print()
    
    errors = matcher.validate(pattern, result)
    if errors:
        print("Validation errors:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("Validation: OK")


if __name__ == '__main__':
    main()
