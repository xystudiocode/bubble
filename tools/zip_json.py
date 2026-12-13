import json
import os
import sys
import tempfile


def compact(path):
    """压缩单个文件，返回 (原字节数, 新字节数)。"""
    old_size = os.path.getsize(path)

    with open(path, "r", encoding="utf-8-sig") as f:   # utf-8-sig 顺便吃掉 BOM
        data = json.load(f)

    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    dirpath = os.path.dirname(os.path.abspath(path))
    mode = os.stat(path).st_mode & 0o7777

    fd, tmp = tempfile.mkstemp(dir=dirpath, prefix=".zip_json.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)          # 原子替换
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

    return old_size, len(text.encode("utf-8"))


def main():
    args = [a for a in sys.argv[1:] if a not in ("-h", "--help")]

    rc = 0
    for path in args:
        try:
            old, new = compact(path)
        except json.JSONDecodeError as e:
            print("zip_json: %s: 不是合法的 JSON: %s" % (path, e), file=sys.stderr)
            rc = 2
        except OSError as e:
            print("zip_json: %s: %s" % (path, e), file=sys.stderr)
            rc = 2
        else:
            saved = old - new
            pct = (saved / old * 100) if old else 0.0
            print("%s: %d -> %d 字节 (省 %d, %.1f%%)" % (path, old, new, saved, pct))
    return rc


if __name__ == "__main__":
    sys.exit(main())