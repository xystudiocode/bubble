# reg_protocol.py
import winreg

# 默认写入当前用户
REG_ROOT = winreg.HKEY_CURRENT_USER
REG_BASE = r"Software\Classes"
WOW = winreg.KEY_WOW64_64KEY  # 统一走 64 位视图，避免 32/64 位分裂

def _delete_tree(root, subpath: str):
    """递归删除注册表键（含所有子键）。不存在则静默返回。"""
    try:
        key = winreg.OpenKey(root, subpath, 0, winreg.KEY_ALL_ACCESS | WOW)
    except FileNotFoundError:
        return
    with key:
        while True:
            try:
                child = winreg.EnumKey(key, 0)
            except OSError:
                break  # 没有子键了
            _delete_tree(root, subpath + "\\" + child)
    # 此时该键已为空，可以删除
    winreg.DeleteKeyEx(root, subpath, WOW, 0)

def register(protocol: str, cmd_line: list[str]):
    """
    注册自定义 URL 协议。
    覆写：先递归删除已存在的同名字键，再重新写入完整结构。
    """
    description = f"{protocol} Protocol"
    base = rf"{REG_BASE}\{protocol}"

    # 1) 覆写：清掉旧项目（避免残留子键/旧命令）
    _delete_tree(REG_ROOT, base)

    # 2) 主键：默认描述 + 必须的 URL Protocol 空值
    with winreg.CreateKeyEx(REG_ROOT, base, 0, winreg.KEY_WRITE | WOW) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, description)
        winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")

    # 3) 命令行：exe 路径加引号，%1 会被替换为完整 URL
    cmd = base + r"\shell\open\command"
    with winreg.CreateKeyEx(REG_ROOT, cmd, 0, winreg.KEY_WRITE | WOW) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, ' '.join(cmd_line))

def unregister(protocol: str):
    """删除协议对应的整个注册表项（含子键）。"""
    _delete_tree(REG_ROOT, rf"{REG_BASE}\{protocol}")

def is_registered(protocol: str) -> bool:
    try:
        winreg.CloseKey(winreg.OpenKey(REG_ROOT, rf"{REG_BASE}\{protocol}", 0, winreg.KEY_READ | WOW))
        return True
    except FileNotFoundError:
        return False
