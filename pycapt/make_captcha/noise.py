from PIL import Image
import numpy as np

_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# 将np数组转化成01 dic 后面会废弃
def mode_to_dic(mode):
    return {(i, j): mode[i, j] for j in range(mode.shape[1]) for i in range(mode.shape[0])}


# 将01 np数组转化为黑白图片
def mode_to_draw(mode):
    arr = np.where(np.asarray(mode) != 0, 255, 0).astype(np.uint8)
    return Image.fromarray(arr).convert("1", dither=Image.Dither.NONE)


# 根据一个点A的RGB值，与周围的8个点的RBG值比较，周围有大于1个不同的，那么考虑一定概率增加噪点
# N: 加噪率 0 < N < 1
# Z: 加噪次数


def more_noise(mode, N, Z, to_img=None, rng=None):
    """在笔画边缘随机加黑色噪点（numpy 向量化实现）。

    与旧实现语义一致：边缘判定始终基于传入的原始 mode（左上、右下角视为白点），
    每个边缘像素在 Z 轮中每轮以概率 N 变黑。会原地修改 mode。
    rng: 可选 numpy.random.Generator，便于复现。
    """
    rng = rng if rng is not None else np.random.default_rng()
    h, w = mode.shape
    if h >= 3 and w >= 3 and Z > 0:
        snapshot = np.array(mode, copy=True)
        snapshot[0, 0] = 1
        snapshot[-1, -1] = 1
        center = snapshot[1:-1, 1:-1]
        edge = np.zeros(center.shape, dtype=bool)
        for dy, dx in _NEIGHBOURS:
            edge |= snapshot[1 + dy : h - 1 + dy, 1 + dx : w - 1 + dx] != center
        # P(hit in at least one of Z rounds) = 1 - (1 - N)^Z, drawn once per pixel
        hit = rng.random(center.shape) < 1.0 - (1.0 - N) ** Z
        mode[1:-1, 1:-1][edge & hit] = 0
    if to_img:
        return mode_to_draw(mode)
    return mode
