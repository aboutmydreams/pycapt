![all](img/all.png)

# 什么是 pycapt

[![Auto CI and Build Tools](https://github.com/aboutmydreams/pycapt/actions/workflows/ci-test.yml/badge.svg)](https://github.com/aboutmydreams/pycapt/actions/workflows/ci-test.yml)
[![Auto Publish to PyPI and GitHub Release](https://github.com/aboutmydreams/pycapt/actions/workflows/release.yml/badge.svg)](https://github.com/aboutmydreams/pycapt/actions/workflows/release.yml)
[![label](https://img.shields.io/badge/%E4%B8%AD%E6%96%87%E6%96%87%E6%A1%A3-ZH-brightgreen)](https://github.com/aboutmydreams/pycapt/blob/main/README_ZH.md)
[![label](https://img.shields.io/badge/English-EN-brightgreen)](https://github.com/aboutmydreams/pycapt/blob/main/README.md)
[![Release Version](https://img.shields.io/github/release/aboutmydreams/pycapt.svg)](https://github.com/aboutmydreams/pycapt/releases)
[![Visits](https://komarev.com/ghpvc/?username=aboutmydreams&repo=way3)](https://github.com/aboutmydreams/pycapt)
[![License](https://img.shields.io/github/license/aboutmydreams/pycapt.svg)](https://github.com/aboutmydreams/pycapt/license)
[![Stars](https://img.shields.io/github/stars/aboutmydreams/pycapt.svg)](https://github.com/aboutmydreams/pycapt/stargazers)
[![Forks](https://img.shields.io/github/forks/aboutmydreams/pycapt.svg)](https://github.com/aboutmydreams/pycapt/network)
[![Downloads](https://pepy.tech/badge/pycapt)](https://pepy.tech/project/pycapt)
[![Contributors](https://img.shields.io/github/contributors/aboutmydreams/pycapt.svg)](https://github.com/aboutmydreams/pycapt/graphs/contributors)

[GitHub 欢迎提 pr，如果有 bug 或新需求 请反馈 issue](https://github.com/aboutmydreams/pycapt/issues)

pycapt 是我在处理验证码时编写的一系列图像处理的算法包，你可以使用它来为图像去噪点、干扰线 以及分割验证码，pycapt 封装了一些关于图形矩阵的方法，例如将图片分割为标准化的矩阵、生成您所需要的训练集图片等，有助于您使用深度学习来进行图像识别。2024 年，pycapt 发布了新的版本，增加了一些 LOGO 生成的方法，可以一键生成 Android 或 iOS Logo。

pycapt 包括处理验证码和生成验证码两部分，多谢我的好友 [exqlnet](https://github.com/exqlnet) [ZhouYingSASA](https://github.com/ZhouYingSASA) 的共同帮助 发布 pycapt 1.0.1

## 依赖与安装

```bash
pip3 install Pillow numpy pycapt
```

或者使用 poetry 安装：

```bash
poetry add Pillow numpy pycapt 
```

### 目录结构

![frcc0](img/files.png)

## 使用 pycapt 进行验证码图像处理

### 导入

```py
import pycapt
from PIL import Image
```

### 图像二值化

**two_valve : 二值化方法，必选参数 img 为图片，可选参数 Threshold** 是灰度阀值，这里可以选择适合的值，默认值是 100 . **返回新处理过的图片**

```py
img = Image.open('./img/frcc0.png')
img = pycapt.two_value(img,Threshold=100)
img.show()
```

![frcc0](img/frcc0.png)

![frcc1](img/frcc1.png)

### 处理噪点

**dele_noise ：消除噪点方法，该方法使用的是八领域去噪点法，N 是领域异点个数，Z 是处理次数，处理次数越多 图形越圆滑**。

```py
img = pycapt.dele_noise(img,N=5,Z=2)
img.show()
```

![frcc2](img/frcc2.png)

### 处理干扰线

**dele_line : 去除干扰线，删除连续的 N 个竖直像素。配合 dele_noise 方法使用效果更佳。**

```py
img = pycapt.dele_line(img,N=4)
img.show()
```

**配合 dele_noise 方法使用效果更佳。**

```py
img = pycapt.dele_line(img,4)
img = pycapt.dele_noise(img,N=4,Z=2)
img = pycapt.dele_line(img,3)
img = pycapt.dele_noise(img,N=4,Z=2)
img = pycapt.dele_line(img,3)
img = pycapt.dele_line(img,2)
img = pycapt.dele_line(img,1)
img.show()
```

![frcc2](img/frcc3.png)

**想要更好的效果，你还可以先使用转置图片的 tran_90(img) 方法 再次使用去除干扰线的方法，最后再转置回来**

```py
img = pycapt.tran_90(img)
img.show()
img = pycapt.dele_line(img,3)
img = pycapt.dele_line(img,2)
img = pycapt.dele_line(img,1)
img = pycapt.tran_90(img)
img.show()
```

![frcc2](img/frcc4.png)

### 斜体矫正

**斜体矫正的目的是为了更好的分割与识别。**原理是平移，将每一行向左或向右平移不同距离，最后形成矫正的效果。pans 就是矫正列表，正左负右平移。pans 列表的元素个数需要是图片的高度，例子中图片 height 是 40.

**rectify_img(img,pans) 返回新的图片。**

```py
pan = [18, 18, 18, 18, 17, 17, 17,\
        16, 16, 16, 15, 15, 15, 15, 14,\
        14, 14, 14, 13, 13, 10, 10,\
        10, 9, 9, 8, 7, 6, 5, 5, 4, \
        4, 4, 4, 4, 3, 1, 0, 0, 0]
img = pycapt.rectify_img(img,pans=pan)
img.show()
```

![frcc2](img/frcc5.png)

如果你觉得太难看了，可以提前使用矫正再使用 dele_line 和 dele_noise, 当然亡羊补牢也不太坏。

```py
img = pycapt.rectify_img(img,pans=pan)
img = pycapt.dele_line(img,3)
img = pycapt.dele_line(img,2)
img = pycapt.dele_line(img,1)
img.show()
```

![frcc2](img/frcc6.png)

### 图形分割

**cut_img_to_img_list** 设置单个图片合适长度后切割，返回该长度的切割图片，该长度可以设置的比较大，该方法会在切割图片的两边补白。你可以将这作为一种标准化图片的方法。

```py
img = Image.open('1.png')
img_list = pycapt.cut_img_to_img_list(img,max_width=30,background=255)
for i in img_list:
    i.show()
```

![frcc2](img/last.png)

当你使用**深度学习**时，还可以使用 **cut_img_to_mode_list(image,max_width)**来获得标准化的数组。

### 图片裁剪

当你的图片 height 可以压缩时，可以使用 **small_img(img,box)** 来裁剪图片，这样可以减少之后学习的计算量。

例如

## 使用 pycapt 生成验证码训练集

### do_captcha 生成验证码训练集

width 验证码图片长度，height 验证码高度，num_of_str 验证码上字符数量 默认 4，font 字体大小 默认 30，gray_value 灰度值 默认 255，font_family 字体文件，在这里可以选择你需要的粗细，样式等，但前提是你电脑上有这种字体。

如果你不知道自己电脑有哪些字体，请点击 [**这里**](https://www.yuque.com/zhiwa/deepin/ahimr7) 。

```py
name,img = pycapt.do_captcha(
        my_str_list=['A','B','C','D','1','2','3'],
        width=160,
        height=40,
        num_of_str=4,
        font=30,
        gray_value=255,
        font_family=None)

print(name)
img.show()

# output： ['C', 'D', '2', 'A']
```

![frcc2](img/do.png)

### 增加噪点

more_noise ：N 是加噪率，0 < N < 1，Z 为处理次数

```py
img = pycapt.more_noise(img,N=0.5,Z=2)
```

![frcc2](img/do1.png)

### 偏移

```py
img = pycapt.img_pan(img,10,3)
```

![frcc2](img/do2.png)

### 倾斜

还是和之前一样, 使用 rectify_img

```py
pan = [18, 18, 18, 18, 17, 17, 17,\
        16, 16, 16, 15, 15, 15, 15, 14,\
        14, 14, 14, 13, 13, 10, 10,\
        10, 9, 9, 8, 7, 6, 5, 5, 4, \
        4, 4, 4, 4, 3, 1, 0, 0, 0]
img = pycapt.rectify_img(img,pans=pan)
```

![frcc2](img/do3.png)

### 加去噪点 变平滑

`clear_train_img` 相当于 dele_line(line,N) 分别对 line 消除了 N=4，3，2，1 的 4 次噪点，也就相当于纵向变平滑了

```py
img = pycapt.show_noise_img(img,0.1,1)
img = pycapt.dele_noise(img,5,2)
img = pycapt.clear_train_img(img)
```

![frcc2](img/do4.png)

这里 你完全可以使用 pycapt 生成深度学习验证码的训练集了。

那如果想要更方便点呢？ 请看这里。

### 直接生成训练集的方法

easy_train_img 返回训练集图片，my_str_list，你的字符集列表，width height 长度高度，num_of_str 显示在验证码图片上的字符串个数，会从你的 my_str_list 中随机挑选，font 显示的字体大小，xpan ypan 左右与上下随机偏移尺寸，rotate 字符随机旋转尺度，noise_N 加噪率（0 < N < 1），noise_Z 加噪次数，gray_value 背景灰度，默认白色，font_family 字体样式，如果你不知道自己电脑有哪些字体，请点击 [**这里**](https://www.yuque.com/zhiwa/deepin/ahimr7) 。

```py
filename,img = pycapt.easy_train_img(
    my_str_list=['A','B','C','D','E'],
    width=30,
    height=32,
    num_of_str=1,
    font=30,
    xpan=3,
    ypan=2,
    rotate=15,
    noise_N=0.3,
    noise_Z=2,
    gray_value=255,
    font_family=None)
```

只要你再写一个循环，**img.save('train_img/{}.png'.format(file_name))** 就可以生成成千上万张训练集图片 获取标签只需要 name = file_name[0] 就可以惹。

![frcc2](img/train.png)

### 2024 年更新: 一键生成 Android 或 iOS Logo

```py
current_dir = os.path.dirname(os.path.abspath(__file__))

# Android
pycapt.generate_android_icon_assets(
    f"{current_dir}/appstore.png", f"{current_dir}/output_directory"
)

# iOS
pycapt.generate_ios_icon_assets(
    f"{current_dir}/appstore.png",
    f"{current_dir}/Assets.xcassets/AppIcon.appiconset",
)
```

第二个参数是你的图标输出目录，如果没有将会默认创建一个。

## 运动验证码与评测框架（实验性）

通用的视觉语言模型智能体已经能破解大多数图像验证码。`pycapt.motion` 生成**运动定义形状验证码**：每一帧单独看都是随机噪点，字符或形状只有在点的协同运动中才能被看到。`pycapt.eval` 则用一组攻击者**实测它到底有多难**，从截图式攻击到白盒自适应攻击。

```py
from pycapt.motion import MotionCaptcha, MotionParams, issue_token, verify_token

gen = MotionCaptcha(MotionParams(jitter=0.3))
ch = gen.generate_text(length=4)      # 或 gen.generate_shape(n_choices=4)
ch.save("captcha.webp")               # 动态 WebP / GIF；不要把 ch.answer 发给前端
token = issue_token(SECRET, ch.answer, ttl=120)   # 无状态、HMAC 签名
verify_token(SECRET, token, user_input)           # -> True / False
```

```bash
python -m pycapt.eval -n 30                       # 默认攻击者
python -m pycapt.eval --sweep jitter=0.3,1.0,1.5  # 难度参数扫描
python -m pycapt.eval --ddddocr                   # 加入 OCR（pip install pycapt[ocr]）
python -m pycapt.eval --study study_dir -n 30     # 导出人类标定实验页面
```

内置攻击者：随机猜测、单帧（截图式智能体能看到的内容）、时间均值/标准差，以及**运动能量**攻击者，它是知道生成算法、字体和布局的白盒自适应攻击者。`VLMAttacker` 可以调用任意 OpenAI 兼容接口（OpenAI、vLLM、Ollama）。

默认参数下的结果（n=30，95% Wilson 置信区间）：

| 攻击者 | 文本（4 个字符） | 形状（4 选 1） |
|---|---|---|
| 随机猜测 | 3% | 23% |
| 单帧 / 时间均值 / 时间标准差 | 0% | 23–27% |
| 运动能量（自适应） | **97%** [83–99] | **90%** [74–97] |

**注意：** 单帧不泄露任何信息，但不需要 AI 的经典运动能量滤波仍能破解默认参数。提高 `jitter` 能降低破解率（1.0 时约为 55%，1.5 时对当前攻击者为 0%），但这些参数下的**人类通过率还没有测过**。上线前请先做人类实验，并且只把它当作多层防御中的一层（配合限流或工作量证明），不要单独使用。

### 2026 性能更新

`dele_noise`、`dele_line`、`rectify_img`、`more_noise` 等函数改为 numpy 向量化实现，**速度提升约 70–160 倍**，输出与旧实现逐字节一致（已对比验证）。同时修复了几个问题：`dele_noise` 在 Z>1 时现在会真正迭代（之前多余的迭代不起作用）；`rectify_mode` 不再无限递归；`cut_img_to_*` 现在会使用 `max_width` 参数（之前写死为 30）。

## Last

理论上只要你使用 pycapt 处理图片，调用各方法，并使用 `easy_train_img` 方法 ,理论上可以解决 90%验证码处理和模拟生成问题，欢迎 star pr 和提 issue，如果你想更了解其中的原理，点击[这里](https://www.yuque.com/zhiwa/deepin/og0te8)，期望听见你的想法或 pr。

### 小额捐赠

如果有所帮助 [请我喝一碗茶](https://www.yuque.com/zhiwa/deepin/hwnhg0)~
