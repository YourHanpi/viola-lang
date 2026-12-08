"""第269轮"经操作系统库扩大编码名接受面"的回归模板填充器（见.ai_changes/0.1/269三、
268.txt二.9的答复"考虑使用操作系统库扩大可用的编码名"）。

Usage:
    python newapi269codec.py <project_id>

Generates: template_projects/newapi269codec_<project_id>/newapi269codec.vla

覆盖 gbk/gb2312/gb18030/big5/shift_jis/euc-kr/euc-jp/cp1252等两平台一致的编码族
（Windows走代码页、POSIX走iconv）、编码名归一化、LookupError/ValueError错误口径、
open的读写往返与限长读取的增量解码、异步调用。8个变体只改变数值、名字后缀与
临时文件名。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "newapi269codec",
                                 "newapi269codec.vla")
    output_dir = os.path.join(project_root, "template_projects",
                              f"newapi269codec_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 2690)
    pid = project_id
    # 每个变体换一组测试数据；字节长度由CPython 3.14现场计算（euc-jp的片假名
    # 每个2字节，早前手写长度错把ー等算成4字节，w269收尾时改为动态计算）
    gbk_variants = ["你好,世界", "编译器开发", "编码名解析", "测试数据表",
                    "运行时库", "增量解码", "代码页转换", "操作系统"]
    gb18030_variants = ["你好𠀀", "世界𠀁", "编码𠀂", "转换𠀃",
                        "解析𠀄", "增量𠀅", "代码𠀆", "系统𠀇"]
    big5_variants = ["繁體中文", "編譯器", "測試", "資料",
                     "運行", "增量", "代碼", "系統"]
    sjis_variants = ["ｱｲｳ", "ｶｷｸ", "ｻｼｽ", "ﾀﾁﾂ",
                     "ﾅﾆﾇ", "ﾊﾋﾌ", "ﾏﾐﾑ", "ﾔﾕﾖ"]
    euckr_variants = ["한국어", "컴파일러", "테스트", "데이터",
                      "런타임", "인코딩", "코드", "시스템"]
    eucjp_variants = ["こんにちは", "コンパイラ", "テスト", "データ",
                      "ランタイム", "コード", "システム", "エンコード"]
    cp1252_variants = ["€§©", "«±»", "¼½¾", "ÀÁÂ",
                       "ÈÉÊ", "ÑÒÓ", "ÙÚÛ", "àáâ"]
    unencodable_variants = [("한", "\\ud55c"), ("식", "\\uc2dd"), ("울", "\\uc6b8"),
                            ("김", "\\uae40"), ("박", "\\ubc15"), ("최", "\\ucd5c"),
                            ("정", "\\uc815"), ("강", "\\uac15")]
    index = int(pid) % 8
    gbk_text = gbk_variants[index]
    gbk_len = len(gbk_text.encode("gbk"))
    gb18030_text = gb18030_variants[index]
    gb18030_len = len(gb18030_text.encode("gb18030"))
    big5_text = big5_variants[index]
    big5_len = len(big5_text.encode("big5"))
    sjis_text = sjis_variants[index]
    sjis_len = len(sjis_text.encode("shift_jis"))
    euckr_text = euckr_variants[index]
    euckr_len = len(euckr_text.encode("euc_kr"))
    eucjp_text = eucjp_variants[index]
    eucjp_len = len(eucjp_text.encode("euc_jp"))
    cp1252_text = cp1252_variants[index]
    cp1252_len = len(cp1252_text.encode("cp1252"))
    unencodable, unencodable_esc = unencodable_variants[index]
    # 限长读取用固定文本"增量解码"（8字节纯双字节gbk）+abc：字节预算语义下
    # read(3)给"增"（第2字符首字节进暂存）、read(5)补齐B4..B8给"量解码"、
    # 剩余"abc"。早前按变体文本的字符切分假设错了（ASCII逗号与补齐字节数
    # 随变体不同），w269收尾时改为固定文本
    limit1 = 3
    limit1_text = "增"
    limit2 = 5
    limit2_text = "量解码"
    limit_rest = "abc"
    async_variants = ["异步编码", "异步解码", "异步往返", "异步解析",
                      "异步转换", "异步增量", "异步代码", "异步系统"]
    substitutions = {
        "${PID}": pid,
        "${REMOVE}": f"r269codecRemove{pid}",
        "${TMPDIR}": ".",
        "${GBK_TEXT}": gbk_text,
        "${GBK_LEN}": str(gbk_len),
        "${GB2312_TEXT}": gbk_text,
        "${GB18030_TEXT}": gb18030_text,
        "${GB18030_LEN}": str(gb18030_len),
        "${BIG5_TEXT}": big5_text,
        "${BIG5_LEN}": str(big5_len),
        "${SJIS_TEXT}": sjis_text,
        "${SJIS_LEN}": str(sjis_len),
        "${EUCKR_TEXT}": euckr_text,
        "${EUCKR_LEN}": str(euckr_len),
        "${EUCJP_TEXT}": eucjp_text,
        "${EUCJP_LEN}": str(eucjp_len),
        "${CP1252_TEXT}": cp1252_text,
        "${CP1252_LEN}": str(cp1252_len),
        "${UNENCODABLE}": unencodable,
        "${UNENCODABLE_ESC}": unencodable_esc,
        "${UNKNOWN_NAME}": f"n269codec-no-such-{pid}",
        "${LIMIT1}": str(limit1),
        "${LIMIT1_TEXT}": limit1_text,
        "${LIMIT2}": str(limit2),
        "${LIMIT2_TEXT}": limit2_text,
        "${LIMIT_REST}": limit_rest,
        "${LIMIT_GBK_TEXT}": "增量解码",
        "${ASYNC_TEXT}": async_variants[index],
        "${LABEL_GBK_LEN}": f"gbk encode length #{pid}",
        "${LABEL_GBK_ROUNDTRIP}": f"gbk roundtrip #{pid}",
        "${LABEL_GBK_CP936}": f"cp936 alias #{pid}",
        "${LABEL_GBK_MS936}": f"ms936 alias #{pid}",
        "${LABEL_GBK_BARE936}": f"bare 936 alias #{pid}",
        "${LABEL_GB2312_SPACES}": f"gb2312 name with spaces #{pid}",
        "${LABEL_GB2312_ROUNDTRIP}": f"gb2312 roundtrip #{pid}",
        "${LABEL_GB18030_LEN}": f"gb18030 encode length #{pid}",
        "${LABEL_GB18030_ROUNDTRIP}": f"gb18030 roundtrip #{pid}",
        "${LABEL_BIG5_LEN}": f"big5 encode length #{pid}",
        "${LABEL_BIG5_ROUNDTRIP}": f"big5 roundtrip #{pid}",
        "${LABEL_BIG5_DASH}": f"big-5 alias #{pid}",
        "${LABEL_BIG5_CP950}": f"cp950 alias #{pid}",
        "${LABEL_SJIS_LEN}": f"shift_jis encode length #{pid}",
        "${LABEL_SJIS_ROUNDTRIP}": f"sjis roundtrip #{pid}",
        "${LABEL_SJIS_CP932}": f"cp932 alias #{pid}",
        "${LABEL_SJIS_CASE}": f"Shift-JIS case #{pid}",
        "${LABEL_EUCKR_LEN}": f"euc_kr encode length #{pid}",
        "${LABEL_EUCKR_CP949}": f"cp949 alias #{pid}",
        "${LABEL_EUCKR_UHC}": f"uhc alias #{pid}",
        "${LABEL_EUCJP_LEN}": f"euc_jp encode length #{pid}",
        "${LABEL_EUCJP_ROUNDTRIP}": f"euc-jp roundtrip #{pid}",
        "${LABEL_CP1252_LEN}": f"cp1252 encode length #{pid}",
        "${LABEL_CP1252_WINDOWS}": f"windows-1252 alias #{pid}",
        "${LABEL_CP1252_BARE}": f"bare 1252 alias #{pid}",
        "${LABEL_NORMALIZE_SPACE}": f"name normalization space #{pid}",
        "${LABEL_NORMALIZE_DOT}": f"name normalization dot #{pid}",
        "${LABEL_UNKNOWN_STRING}": f"string.encode unknown encoding #{pid}",
        "${LABEL_UNKNOWN_DECODE}": f"string.decode unknown encoding #{pid}",
        "${LABEL_UNKNOWN_OPEN}": f"open unknown encoding #{pid}",
        "${LABEL_UTF7}": f"utf-7 rejected on both platforms #{pid}",
        "${LABEL_GBK_DECODE_ERR}": f"gbk decode error text #{pid}",
        "${LABEL_GBK_ENCODE_ERR}": f"gbk encode error text #{pid}",
        "${LABEL_CP1252_DECODE_ERR}": f"cp1252 decode error text #{pid}",
        "${LABEL_CP1252_ENCODE_ERR}": f"cp1252 encode error text #{pid}",
        "${LABEL_GBK_TRUNC_ERR}": f"gbk truncated decode error #{pid}",
        "${LABEL_OPEN_GBK}": f"open gbk roundtrip #{pid}",
        "${LABEL_LIMIT1}": f"open gbk limited read first #{pid}",
        "${LABEL_LIMIT2}": f"open gbk limited read second #{pid}",
        "${LABEL_LIMIT_REST}": f"open gbk limited read rest #{pid}",
        "${LABEL_OPEN_SJIS}": f"open shift_jis readline #{pid}",
        "${LABEL_OPEN_CP1252}": f"open cp1252 roundtrip #{pid}",
        "${LABEL_OPEN_ENCODE_ERR}": f"open gbk encode error #{pid}",
        "${LABEL_OPEN_ENCODE_NOTHING}": f"open encode error writes nothing #{pid}",
        "${LABEL_ASYNC_GBK}": f"async gbk roundtrip #{pid}",
        "${LABEL_ASYNC_SJIS}": f"async shift_jis roundtrip #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"newapi269codec: unsubstituted placeholder in generated "
                         f"source: {content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "newapi269codec.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python newapi269codec.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
