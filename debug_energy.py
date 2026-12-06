import ctypes
from ctypes import wintypes
import sys
import platform

def _windows_24h2_or_later() -> bool:
    """
    判断当前 Windows 系统的 Build 版本是否 >= 26100（24H2）。
    非 Windows 系统返回 False。
    """
    if sys.platform != "win32":
        return False

    try:
        # 获取 Windows 版本信息
        win_version = sys.getwindowsversion()
        # 直接访问 .build 属性进行判断
        return win_version.build >= 26100
    except AttributeError:
        # 极少数情况下如果 sys.getwindowsversion 不可用，尝试回退方案
        # 注意：platform 模块的解析方式可能不如 sys 模块直接
        version_str = platform.version()
        try:
            build_str = version_str.split('.')[-1]
            return int(build_str) >= 26100
        except (ValueError, IndexError):
            return False

# 定义 EnergySaverStatusGUID 结构
class EnergySaverStatusGUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

def EnergySaverStatus2():
    '''
    在 windows 上使用 未公开API判断处于 24H2 以上的新版节能 (EnergySaverStatus2 API 无 python 封装)

    因为是未公开API，可能会失效。
    '''

    if not _windows_24h2_or_later():
        return False # 24H2 以下无新版节能模式

    # 加载 powrprof.dll
    powrprof = ctypes.windll.powrprof
    # 设置函数参数和返回类型
    powrprof.PowerGetEffectiveOverlayScheme.argtypes = [ctypes.POINTER(EnergySaverStatusGUID)]
    powrprof.PowerGetEffectiveOverlayScheme.restype = ctypes.c_ulong

    effective_guid = EnergySaverStatusGUID()
    # 调用 API
    result = powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(effective_guid))
    
    if result != 0:
        # 0 表示成功
        return result

    # 将 EnergySaverStatusGUID 结构转换为标准字符串格式以便比较
    guid_str = f"{{{effective_guid.Data1:08X}-{effective_guid.Data2:04X}-{effective_guid.Data3:04X}-" \
               f"{''.join(f'{b:02X}' for b in effective_guid.Data4[:2])}-" \
               f"{''.join(f'{b:02X}' for b in effective_guid.Data4[2:])}}}"
    
    better_battery_guid = "{961CC777-2547-4F9D-8174-7D86181B8A7A}"
    
    if guid_str.upper() == better_battery_guid.upper():
        return True
    else:
        return False

# 使用
active = EnergySaverStatus2()
print(active)