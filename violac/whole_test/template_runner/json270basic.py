"""json270basic 模板填充器（viola.util.json 第一期回归，270轮）。

Usage:
    python json270basic.py <project_id>

Generates: template_projects/json270basic_<project_id>/json270basic.vla

覆盖 parse/dumps/JsonValue类族（见模板文件头），8个变体只改变数值、
字符串内容与标签文本。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "json270basic", "json270basic.vla")
    output_dir = os.path.join(project_root, "template_projects", f"json270basic_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    pid = project_id
    int_a = 41 + int(pid) % 8
    float_a = f"{0.5 + int(pid) / 8}"
    substitutions = {
        "${PID}": pid,
        "${INT_A}": str(int_a),
        "${FLOAT_A}": float_a,
        "${STR_A}": f"s{pid}",
        "${KEY_A}": f"k{pid}",
        # 含中文、emoji（非BMP）与é（ Latin-1区）：模板里写原文，断言payload
        "${CJK_A_RAW}": "中文😀é",
        # ensure_ascii口径的dumps输出（Viola源码里反斜杠要再转义一层）
        "${CJK_A_ESC}": "\\\\u4e2d\\\\u6587\\\\ud83d\\\\ude00\\\\u00e9",
        "${LABEL_PARSE_NULL}": f"parse null #{pid}",
        "${LABEL_NULL_KIND}": f"null isNull #{pid}",
        "${LABEL_NULL_CONST}": f"null kind const #{pid}",
        "${LABEL_PARSE_TRUE}": f"parse true #{pid}",
        "${LABEL_TRUE_PAYLOAD}": f"true payload #{pid}",
        "${LABEL_PARSE_FALSE}": f"parse false #{pid}",
        "${LABEL_FALSE_PAYLOAD}": f"false payload #{pid}",
        "${LABEL_PARSE_ZERO}": f"parse zero #{pid}",
        "${LABEL_ZERO_PAYLOAD}": f"zero payload #{pid}",
        "${LABEL_PARSE_POS}": f"parse positive int #{pid}",
        "${LABEL_POS_PAYLOAD}": f"positive int payload #{pid}",
        "${LABEL_PARSE_NEG}": f"parse negative int #{pid}",
        "${LABEL_NEG_PAYLOAD}": f"negative int payload #{pid}",
        "${LABEL_PARSE_FLOAT}": f"parse float #{pid}",
        "${LABEL_FLOAT_KIND}": f"float kind #{pid}",
        "${LABEL_FLOAT_PAYLOAD}": f"float payload #{pid}",
        "${LABEL_ASFLOAT_INT}": f"asFloat converts JsonInt #{pid}",
        "${LABEL_PARSE_STR}": f"parse string #{pid}",
        "${LABEL_STR_PAYLOAD}": f"string payload #{pid}",
        "${LABEL_PARSE_NEST}": f"parse nested #{pid}",
        "${LABEL_NEST_KIND}": f"nested kind #{pid}",
        "${LABEL_NEST_LEN}": f"nested length #{pid}",
        "${LABEL_NEST0}": f"nested elem0 #{pid}",
        "${LABEL_NEST1}": f"nested elem1 #{pid}",
        "${LABEL_NEST_EMPTY}": f"nested empty array elem #{pid}",
        "${LABEL_NEST_OBJ}": f"nested object elem #{pid}",
        "${LABEL_PARSE_ESC}": f"parse escapes #{pid}",
        "${LABEL_ESC_PAYLOAD}": f"escape payload #{pid}",
        "${LABEL_PARSE_PAIR}": f"parse surrogate pair escape #{pid}",
        "${LABEL_PARSE_PAIR_RAW}": f"parse raw emoji #{pid}",
        "${LABEL_PAIR_ROUNDTRIP}": f"surrogate pair equals raw #{pid}",
        "${LABEL_PAIR_UNITS}": f"surrogate pair unit count #{pid}",
        "${LABEL_PARSE_LONE}": f"parse lone surrogate #{pid}",
        "${LABEL_LONE_UNITS}": f"lone surrogate unit count #{pid}",
        "${LABEL_LONE_DUMPS}": f"lone surrogate dumps #{pid}",
        "${LABEL_PARSE_CTL}": f"parse control escapes #{pid}",
        "${LABEL_CTL_DUMPS}": f"control escape dumps #{pid}",
        "${LABEL_PARSE_DUP}": f"parse duplicate keys #{pid}",
        "${LABEL_DUP_LEN}": f"duplicate key count #{pid}",
        "${LABEL_DUP_ORDER}": f"duplicate key order #{pid}",
        "${LABEL_DUP_LAST}": f"duplicate key last wins #{pid}",
        "${LABEL_OBJECT_GET_DEFAULT_MISS}": f"JsonObject.get returns default on miss #{pid}",
        "${LABEL_OBJECT_GET_DEFAULT_HIT}": f"JsonObject.get returns value when present #{pid}",
        "${LABEL_DEPTH_CONST}": f"max depth constant #{pid}",
        "${LABEL_DEPTH_OK}": f"parse depth 200 ok #{pid}",
        "${LABEL_DEPTH_KIND}": f"depth 200 kind #{pid}",
        "${LABEL_DEPTH_OVER}": f"parse depth 201 fails #{pid}",
        "${LABEL_DEPTH_TEXT}": f"depth error text #{pid}",
        "${LABEL_DEPTH_POS}": f"depth error position #{pid}",
        "${LABEL_DEPTH_ADJUST_OK}": f"adjusted max depth accepts boundary #{pid}",
        "${LABEL_DEPTH_ADJUST_FAIL}": f"adjusted max depth rejects excess #{pid}",
        "${LABEL_DEPTH_ADJUST_TEXT}": f"adjusted max depth appears in error #{pid}",
        "${LABEL_ERR_EMPTY}": f"error empty input #{pid}",
        "${LABEL_ERR_EMPTY_TEXT}": f"error empty input text #{pid}",
        "${LABEL_ERR_WS}": f"error whitespace input #{pid}",
        "${LABEL_ERR_WS_TEXT}": f"error whitespace input text #{pid}",
        "${LABEL_ERR_LIT}": f"error bad literal #{pid}",
        "${LABEL_ERR_LIT_TEXT}": f"error bad literal text #{pid}",
        "${LABEL_ERR_LEADZERO}": f"error leading zero #{pid}",
        "${LABEL_ERR_LEADZERO_TEXT}": f"error leading zero text #{pid}",
        "${LABEL_ERR_DOT}": f"error trailing dot #{pid}",
        "${LABEL_ERR_DOT_TEXT}": f"error trailing dot text #{pid}",
        "${LABEL_ERR_EXP}": f"error bare exponent #{pid}",
        "${LABEL_ERR_EXP_TEXT}": f"error bare exponent text #{pid}",
        "${LABEL_ERR_MINUS}": f"error bare minus #{pid}",
        "${LABEL_ERR_MINUS_TEXT}": f"error bare minus text #{pid}",
        "${LABEL_ERR_COMMA}": f"error missing comma #{pid}",
        "${LABEL_ERR_COMMA_TEXT}": f"error missing comma text #{pid}",
        "${LABEL_ERR_COLON}": f"error missing colon #{pid}",
        "${LABEL_ERR_COLON_TEXT}": f"error missing colon text #{pid}",
        "${LABEL_ERR_KEY}": f"error unquoted key #{pid}",
        "${LABEL_ERR_KEY_TEXT}": f"error unquoted key text #{pid}",
        "${LABEL_ERR_UNTERM}": f"error unterminated string #{pid}",
        "${LABEL_ERR_UNTERM_TEXT}": f"error unterminated string text #{pid}",
        "${LABEL_ERR_ESC}": f"error invalid escape #{pid}",
        "${LABEL_ERR_ESC_TEXT}": f"error invalid escape text #{pid}",
        "${LABEL_ERR_UESC}": f"error invalid unicode escape #{pid}",
        "${LABEL_ERR_UESC_TEXT}": f"error invalid unicode escape text #{pid}",
        "${LABEL_ERR_CTL}": f"error control character #{pid}",
        "${LABEL_ERR_CTL_TEXT}": f"error control character text #{pid}",
        "${LABEL_ERR_TRAIL_A}": f"error trailing comma array #{pid}",
        "${LABEL_ERR_TRAIL_A_TEXT}": f"error trailing comma array text #{pid}",
        "${LABEL_ERR_TRAIL_O}": f"error trailing comma object #{pid}",
        "${LABEL_ERR_TRAIL_O_TEXT}": f"error trailing comma object text #{pid}",
        "${LABEL_ERR_EXTRA}": f"error extra data #{pid}",
        "${LABEL_ERR_EXTRA_TEXT}": f"error extra data text #{pid}",
        "${LABEL_ERR_BOM}": f"error BOM #{pid}",
        "${LABEL_ERR_BOM_TEXT}": f"error BOM text #{pid}",
        "${LABEL_DUMPS_EMPTY_A}": f"dumps empty array #{pid}",
        "${LABEL_DUMPS_EMPTY_B}": f"dumps empty object #{pid}",
        "${LABEL_DUMPS_OBJ}": f"dumps object parse #{pid}",
        "${LABEL_DUMPS_COMPACT}": f"dumps compact #{pid}",
        "${LABEL_DUMPS_PRETTY2}": f"dumps pretty two spaces #{pid}",
        "${LABEL_DUMPS_PRETTY_EMPTY}": f"dumps pretty empty indent #{pid}",
        "${LABEL_DUMPS_NEST}": f"dumps nested parse #{pid}",
        "${LABEL_DUMPS_PRETTY_TAB}": f"dumps pretty tab indent #{pid}",
        "${LABEL_DUMPS_EM}": f"dumps empty inline pretty #{pid}",
        "${LABEL_DUMPS_EM_TEXT}": f"dumps empty inline pretty text #{pid}",
        "${LABEL_PARSE_NAN}": f"parse NaN #{pid}",
        "${LABEL_NAN_PAYLOAD}": f"NaN payload #{pid}",
        "${LABEL_NAN_DUMPS}": f"NaN dumps #{pid}",
        "${LABEL_PARSE_INF}": f"parse Infinity #{pid}",
        "${LABEL_INF_ROUNDTRIP}": f"Infinity roundtrip #{pid}",
        "${LABEL_PARSE_NINF}": f"parse -Infinity #{pid}",
        "${LABEL_NINF_ROUNDTRIP}": f"-Infinity roundtrip #{pid}",
        "${LABEL_PARSE_BIGINT}": f"parse big integer #{pid}",
        "${LABEL_BIGINT_KIND}": f"big integer float kind #{pid}",
        "${LABEL_BIGINT_DUMPS}": f"big integer float dumps #{pid}",
        "${LABEL_PARSE_IMAX}": f"parse int64 max #{pid}",
        "${LABEL_IMAX_PAYLOAD}": f"int64 max payload #{pid}",
        "${LABEL_PARSE_IMIN}": f"parse int64 min #{pid}",
        "${LABEL_IMIN_PAYLOAD}": f"int64 min payload #{pid}",
        "${LABEL_F01}": f"float 0.1 parse #{pid}",
        "${LABEL_F01_TEXT}": f"float 0.1 dumps #{pid}",
        "${LABEL_F1E16}": f"float 1e16 parse #{pid}",
        "${LABEL_F1E16_TEXT}": f"float 1e16 dumps #{pid}",
        "${LABEL_F1E5}": f"float 1e-5 parse #{pid}",
        "${LABEL_F1E5_TEXT}": f"float 1e-5 dumps #{pid}",
        "${LABEL_FNEG0}": f"float -0.0 parse #{pid}",
        "${LABEL_FNEG0_TEXT}": f"float -0.0 dumps #{pid}",
        "${LABEL_F1P0}": f"float 1.0 parse #{pid}",
        "${LABEL_F1P0_TEXT}": f"float 1.0 dumps #{pid}",
        "${LABEL_PARSE_CJK}": f"parse CJK emoji string #{pid}",
        "${LABEL_CJK_PAYLOAD}": f"CJK emoji payload #{pid}",
        "${LABEL_CJK_DUMPS}": f"CJK emoji ensure_ascii dumps #{pid}",
        "${LABEL_CJK_REPARSE}": f"CJK emoji reparse #{pid}",
        "${LABEL_CJK_REPARSE_EQ}": f"CJK emoji reparse equals #{pid}",
        "${LABEL_RT_NULL}": f"roundtrip null #{pid}",
        "${LABEL_RT_TRUE}": f"roundtrip true #{pid}",
        "${LABEL_RT_INT}": f"roundtrip int #{pid}",
        "${LABEL_RT_INT_NEG}": f"roundtrip negative int #{pid}",
        "${LABEL_RT_FLOAT}": f"roundtrip float #{pid}",
        "${LABEL_RT_STR}": f"roundtrip string #{pid}",
        "${LABEL_RT_EMPTY_A}": f"roundtrip empty array #{pid}",
        "${LABEL_RT_EMPTY_O}": f"roundtrip empty object #{pid}",
        "${LABEL_RT_ARR}": f"roundtrip array #{pid}",
        "${LABEL_RT_OBJ}": f"roundtrip object #{pid}",
        "${LABEL_RT_NEST}": f"roundtrip nested #{pid}",
        "${LABEL_ASYNC_KIND}": f"async parse kind #{pid}",
        "${LABEL_ASYNC_DUMPS}": f"async dumps compact #{pid}",
        "${LABEL_ASYNC_PRETTY}": f"async dumps pretty #{pid}",
        "${LABEL_ASYNC_LONE}": f"async lone surrogate #{pid}",
        "${LABEL_ASYNC_NAN}": f"async NaN payload #{pid}",
        "${LABEL_ASYNC_NAN_DUMPS}": f"async NaN dumps #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"json270basic: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "json270basic.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python json270basic.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
