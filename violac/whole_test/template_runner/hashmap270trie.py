"""哈希表trie化（270轮）的回归模板填充器（269.txt二.1的用户答复、见.ai_changes/0.1/75）。

Usage:
    python hashmap270trie.py <project_id>

Generates: template_projects/hashmap270trie_<project_id>/hashmap270trie.vla

覆盖 dict（put/get/has/remove/get(key,default)/length/keys/values/toString，
string/int64/bool键）、不可变语义（旧对象观察点不变+分叉互不影响）、扩容压力
（≥5000键顺序插入全命中+伪随机删一半再验证）、碰撞压力（恒0哈希器≥50键可查
可删）、set（add/has/remove/addAll/removeAll/values/toString/去重）、
fromPairs/putAll（重复键取最后值、长度不等抛ValueError）、异步路径与性能冒烟
（≥20000次put+全量get）。
8个变体只改变数值、伪随机种子与标签文本。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "hashmap270trie", "hashmap270trie.vla")
    output_dir = os.path.join(project_root, "template_projects", f"hashmap270trie_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    pid = int(project_id)
    # 压力规模与种子按变体走：保证8个变体的"随机"删除序列互不相同，
    # 规模也在5000/20000的口径上略有浮动（覆盖不同的trie形状）。
    n1 = 5000 + pid * 137          # 扩容压力键数
    m = 20000 + pid * 331          # 性能冒烟键数
    seed = 88172645463325252 + pid * 7919
    akey = n1 // 2                 # 异步get的键（必在表里）
    akey2 = n1 // 3                # 异步has的键
    pid_text = str(project_id)

    substitutions = {
        "${PID}": pid_text,
        "${N1}": str(n1),
        "${M}": str(m),
        "${SEED}": f"{seed}u64",
        "${AKEY}": str(akey),
        "${AKEY2}": str(akey2),
        "${LABEL_EMPTY_LEN}": f"empty dict length #{pid_text}",
        "${LABEL_EMPTY_TOSTRING}": f"empty dict toString #pid {pid_text}",
        "${LABEL_EMPTY_HAS}": f"empty dict has #pid {pid_text}",
        "${LABEL_EMPTY_GET}": f"empty dict get zero #pid {pid_text}",
        "${LABEL_EMPTY_GETDEF}": f"empty dict get default #pid {pid_text}",
        "${LABEL_HASH_UTF16}": f"string hash accepts UTF-16 surrogate code units #{pid_text}",
        "${LABEL_SIPHASH_STABLE}": f"process-keyed string hash is stable within this run #{pid_text}",
        "${LABEL_BOOL_KEYS}": f"bool keys specialize correctly #{pid_text}",
        "${LABEL_FLOAT_KEYS}": f"float keys specialize with a collision hasher #{pid_text}",
        "${LABEL_ARRAY_KEYS}": f"array keys specialize with a collision hasher #{pid_text}",
        "${LABEL_CLASS_KEYS}": f"class keys use custom equality and hasher #{pid_text}",
        "${LABEL_BOOL_SET}": f"bool set default factory #{pid_text}",
        "${LABEL_EMPTY_REMOVE}": f"empty dict remove keeps empty #pid {pid_text}",
        "${LABEL_LEN3}": f"dict length after 3 puts #{pid_text}",
        "${LABEL_GET3}": f"dict get a/b/c #{pid_text}",
        "${LABEL_HAS3}": f"dict has a/b/c and miss #pid {pid_text}",
        "${LABEL_OVERWRITE}": f"dict put overwrite same key #{pid_text}",
        "${LABEL_TOSTRING_SINGLE}": f"dict toString single entry #{pid_text}",
        "${LABEL_TOSTRING_SHAPE}": f"dict toString braces shape #{pid_text}",
        "${LABEL_TOSTRING_ENTRIES}": f"dict toString contains entries #{pid_text}",
        "${LABEL_KSLEN}": f"dict keys/values length #{pid_text}",
        "${LABEL_PAIRS}": f"dict keys/values pairing #{pid_text}",
        "${LABEL_REMOVE_MISS}": f"dict remove missing key keeps content #{pid_text}",
        "${LABEL_IMM_LEN}": f"immutable old length #{pid_text}",
        "${LABEL_IMM_HAS}": f"immutable old has #{pid_text}",
        "${LABEL_IMM_GET}": f"immutable old get #{pid_text}",
        "${LABEL_IMM_KEYS}": f"immutable old keys order #{pid_text}",
        "${LABEL_IMM_VALUES}": f"immutable old values order #{pid_text}",
        "${LABEL_IMM_TOSTRING}": f"immutable old toString #{pid_text}",
        "${LABEL_IMM_NEWCONTENT}": f"updated dict content #{pid_text}",
        "${LABEL_FORK1}": f"fork1 content #{pid_text}",
        "${LABEL_FORK2}": f"fork2 content #{pid_text}",
        "${LABEL_FORK_OLD}": f"base dict untouched by forks #{pid_text}",
        "${LABEL_FORK_DIFF}": f"forks render differently #{pid_text}",
        "${LABEL_STRESS_LEN}": f"stress {n1} insert length #{pid_text}",
        "${LABEL_STRESS_HIT}": f"stress {n1} all hit #{pid_text}",
        "${LABEL_STRESS_MISS}": f"stress missing key miss #{pid_text}",
        "${LABEL_STRESS_SPLIT}": f"stress random half removed verify #{pid_text}",
        "${LABEL_STRESS_HALFLEN}": f"stress half length bounds #{pid_text}",
        "${LABEL_STRESS_REBUILD}": f"stress rebuild to full #{pid_text}",
        "${LABEL_COLL_LEN}": f"collision 60 keys length #{pid_text}",
        "${LABEL_COLL_HIT}": f"collision 60 keys all hit #{pid_text}",
        "${LABEL_COLL_HALFLEN}": f"collision half removed length #{pid_text}",
        "${LABEL_COLL_SPLITHIT}": f"collision split verify #{pid_text}",
        "${LABEL_COLL_EMPTY}": f"collision removed to empty #{pid_text}",
        "${LABEL_SET_EMPTY}": f"set empty toString #{pid_text}",
        "${LABEL_SET_DEDUPE}": f"set duplicate add keeps length #{pid_text}",
        "${LABEL_SET_HAS}": f"set has #{pid_text}",
        "${LABEL_SET_REMOVE}": f"set remove #{pid_text}",
        "${LABEL_SET_REMOVEMISS}": f"set remove missing keeps length #{pid_text}",
        "${LABEL_SET_BATCH}": f"set addAll/removeAll #{pid_text}",
        "${LABEL_SET_TOSTRING}": f"set toString shape and entries #{pid_text}",
        "${LABEL_SET_VALUES}": f"set values length #{pid_text}",
        "${LABEL_SET_INT}": f"int set dedupe and has #{pid_text}",
        "${LABEL_FROMPAIRS}": f"fromPairs duplicate key last wins #{pid_text}",
        "${LABEL_FROMPAIRS_EMPTY}": f"fromPairs empty #{pid_text}",
        "${LABEL_FROMPAIRS_THROW}": f"fromPairs length mismatch ValueError #{pid_text}",
        "${LABEL_PUTALL}": f"putAll batch content #{pid_text}",
        "${LABEL_PUTALL_THROW}": f"putAll length mismatch ValueError #{pid_text}",
        "${LABEL_ASYNC_GET}": f"async get #{pid_text}",
        "${LABEL_ASYNC_HAS}": f"async has #{pid_text}",
        "${LABEL_ASYNC_GETDEF}": f"async get default #{pid_text}",
        "${LABEL_PERF_LEN}": f"perf {m} puts length #{pid_text}",
        "${LABEL_PERF_HIT}": f"perf {m} all hit #{pid_text}",
        "${LABEL_PERF_TIME}": f"perf {m} puts+get within 30s #{pid_text}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"hashmap270trie: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "hashmap270trie.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python hashmap270trie.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
