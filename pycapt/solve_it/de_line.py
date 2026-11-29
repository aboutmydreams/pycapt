from PIL import Image
import numpy as np



# 将图片转化为数组 这里会预先灰度化
def get_modes(img, Threshold=100):
    img = img.convert("L")
    mode = np.array(img)
    mode = np.where(mode < Threshold, 0, 1)
    return mode


# 左平移 D为正，右平移，D为负，左平移
def pan(line, D):
    if D == 0:
        return line
    else:
        line = line[D:] + line[:D]
    return line


def _pan_rows(mode, pans):
    """按行循环平移（向量化），语义与逐行调用 pan(line, D) 一致。"""
    h, w = mode.shape
    shifts = np.asarray(list(pans[:h]), dtype=np.int64)
    # 列表切片语义：|D| > w 时 line[D:] + line[:D] 等于原行
    shifts = np.where(np.abs(shifts) > w, 0, shifts)
    idx = (np.arange(w)[None, :] + shifts[:, None]) % w
    return mode[np.arange(h)[:, None], idx]


def _fill_vertical_gaps(mode, N):
    """把每一列中长度恰好为 N、上下都被白点(1)包围的黑色(0)竖线段填成白色。"""
    mode = np.array(mode, copy=True)
    h = mode.shape[0]
    if N <= 0 or h - N - 1 < 1:
        return mode
    # 起点 i 取值 1 .. h-N-1
    stop = h - N
    cond = (mode[0 : stop - 1] == 1) & (mode[N + 1 : h] == 1)
    for k in range(N):
        cond &= mode[1 + k : stop + k] == 0
    for k in range(N):
        mode[1 + k : stop + k][cond] = 1
    return mode


# N 干扰线纵向像素点个数
def clear_line(image, N, pans=None):
    mode = get_modes(image)
    mode = _fill_vertical_gaps(mode, N)
    array_mode = np.where(mode == 1, 255, 0).astype("uint8")
    if pans:
        array_mode = _pan_rows(array_mode, pans)
    image = Image.fromarray(array_mode).convert("RGB")
    return image


# 判断列表中连续的 N 个位置是否是0,且相邻位置是1，替换掉这 N 个 0（保留旧接口）
def is_three0(column, N):
    if N == 0:
        return column
    col = np.asarray(column).reshape(-1, 1)
    return _fill_vertical_gaps(col, N).ravel().tolist()


# 处理真实图片
def clear_my_line(img):
    panD_list = [
        18,
        18,
        18,
        18,
        17,
        17,
        17,
        16,
        16,
        16,
        15,
        15,
        15,
        15,
        14,
        14,
        14,
        14,
        13,
        13,
        10,
        10,
        10,
        9,
        9,
        8,
        7,
        6,
        5,
        5,
        4,
        4,
        4,
        4,
        4,
        3,
        1,
        0,
        0,
        0,
    ]
    img2 = clear_line(img, 4)
    img2 = clear_line(img2, 3, panD_list)
    img2 = clear_line(img2, 4)
    img2 = clear_line(img2, 3)
    img2 = clear_line(img2, 2)
    img2 = clear_line(img2, 1)
    return img2


# 清理训练集
def clear_my_train_img(img):
    # panD_list = [18, 18, 18, 18, 17, 17, 17, 16, 16, 16, 15, 15, 15, 15, 14, 14, 14, 14, 13, 13, 10, 10, 10, 9, 9, 8, 7, 6, 5, 5, 4, 4, 4, 4, 4, 3, 1, 0, 0, 0]
    img2 = clear_line(img, 4)
    img2 = clear_line(img2, 3)
    img2 = clear_line(img2, 2)
    img2 = clear_line(img2, 1)
    return img2


# 斜体图片纠正
def rectify_img(image, pans):
    mode = get_modes(image)
    new_mode = np.where(_pan_rows(mode, pans) < 1, 0, 255)
    array_mode = np.array(new_mode).astype("uint8")
    image = Image.fromarray(array_mode).convert("RGB")
    return image


### 测试：
"""
img = Image.open('1.png')
pan0 = [18, 18, 18, 18, 17, 17, 17,\
        16, 16, 16, 15, 15, 15, 15, 14,\
        14, 14, 14, 13, 13, 10, 10,\
        10, 9, 9, 8, 7, 6, 5, 5, 4, \
        4, 4, 4, 4, 3, 1, 0, 0, 0]

def contrast(num):
    return -num

pan1 = list(map(contrast,pan0))
print(pan)
img = rectify_img(img,pans=pan1)
img.show()
"""


# 斜体矩阵纠正
def rectify_mode(mode, pans):
    return _pan_rows(np.asarray(mode), pans).astype("uint8")
