# 去除噪点
from PIL import Image
import numpy as np


# 根据一个点 A 的 RGB 值，与周围的 8 个点的 RBG 值比较，设定一个值N（0 < N < 8），当 A 的 RGB 值与周围 8 个点的 RGB 相等数小于 N 时，此点为噪点
# G: Integer 图像二值化阀值
# N: Integer 降噪率 0 < N < 8
# Z: Integer 降噪次数

# 8 邻域偏移量 (dy, dx)
_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def two_value(image, G):
    """二值字典 {(x, y): 0/1}，保留旧接口；内部已不再使用。"""
    arr = np.asarray(image.convert("L"))
    binary = (arr > G).astype(int)
    h, w = binary.shape
    return {(x, y): int(binary[y, x]) for y in range(h) for x in range(w)}


def get_modes(img, Threshold=100):
    img = img.convert("L")
    mode = np.array(img)
    mode = np.where(mode < Threshold, 0, 1)
    return mode


def mode_to_img(mode, background=None):
    if background:
        mode = np.where(mode < 1, 0, background)
    array_mode = np.array(mode).astype("uint8")
    image = Image.fromarray(array_mode).convert("RGB")
    return image


def count_same_neighbours(mode):
    """对内部像素统计 8 邻域中与自身取值相同的个数，返回 (h-2, w-2) 数组。"""
    center = mode[1:-1, 1:-1]
    h, w = mode.shape
    same = np.zeros(center.shape, dtype=np.int8)
    for dy, dx in _NEIGHBOURS:
        same += mode[1 + dy : h - 1 + dy, 1 + dx : w - 1 + dx] == center
    return same


def clear_noise(image, N, Z):
    """八邻域降噪（numpy 向量化实现）。

    每次迭代：内部像素若 8 邻域中与自身相同的点少于 N 个，则翻转。
    与旧实现不同，迭代 Z 次时每一轮都基于上一轮的结果，因此 Z 越大图像越平滑
    （旧实现每轮都读取同一份原始数据，Z > 1 实际上没有效果）。
    """
    gray = np.asarray(image.convert("L"))
    mode = (gray >= 100).astype(np.int8)
    if mode.shape[0] < 3 or mode.shape[1] < 3:
        return mode_to_img(mode, 255)
    for i in range(Z):
        # 第一轮的邻域判断与旧实现一致使用 >100（输出使用 >=100）
        snapshot = (gray > 100).astype(np.int8) if i == 0 else mode.copy()
        # 与旧实现保持一致：左上角与右下角视为白点
        snapshot[0, 0] = 1
        snapshot[-1, -1] = 1
        noisy = count_same_neighbours(snapshot) < N
        inner = mode[1:-1, 1:-1]
        inner[noisy] = 1 - snapshot[1:-1, 1:-1][noisy]
    return mode_to_img(mode, 255)


def save_img(filename, size, img_dic):
    w, h = size
    arr = np.zeros((h, w), dtype=np.uint8)
    for (x, y), v in img_dic.items():
        if v:
            arr[y, x] = 255
    Image.fromarray(arr).convert("1", dither=Image.Dither.NONE).save(filename)
