# 个人时光

一个功能类似于谷歌相册的个人照片管理软件。

# Personal_Moments

An offline photo managing application for sorting personal photos with similar functions of Google Photo.

## 功能

- 根据创建时间进行整理：同一天创建的图片位于同一文件夹中
- 根据创建时间所在周进行整理：同一周创建的图片位于同一文件夹内
- 根据位置进行整理：将照片按照省份/城市/城区三级层级进行整理
- 根据人进行整理：通过照片中包含的人（脸）进行分类，每个人拥有各自独立的文件夹
- 根据类别标签进行整理：通过对照片属性的判断，相同属性的照片位于同一文件夹中

## Functions

- sort by creation date: all images created in the same day are in the same directory
- sort by creation week: all images created in the same week are in the same directory
- sort by place: sort image by province, city and district
- sort by people: sort by human (face/faces) in image, every person has a directory of all images belonged to himself/herself
- sort by thing: sort image by thing attribution tags

## 实现方法

- 根据创建时间进行整理：读取图片EXIF；如果不存在EXIF，则读取文件属性信息中的时间
- 根据创建时间所在周进行整理：根据创建时间计算得到所在周
- 根据位置进行整理：读取照片EXIF中的GPS信息，然后调取腾讯lbs API；如果不存在，则跳过
- 根据人进行整理：调用dlib的人脸检测和人脸识别模型进行分类
- 根据类别标签进行整理：通过DNN模型判断照片的属性

## Implementation

- sort by creation date: read EXIF of image; if EXIF doesn't exist, read time stamp in file attributes
- sort by creation week: calculate week by creation date
- sort by place: read GPS information in EXIF of image, and then invoke Tencent lbs API; if EXIF doesn't exist, jump
- sort by people: invoke dlib's face detection and recognition model
- sort by thing: calculate classification tags by DNN model

## UI功能

![Date](/description/date.png)

1. 日期分类

  - 同一天创建的图片位于同一目录中；双击某一日期的目录，即可查看该日期中的所有图片。

  - 你也可以通过限定起始日期，搜索某一时间范围内的所有图片。

![Place](/description/place.png)

2. 地点分类

  - 根据照片的定位信息，你可以浏览某一城市/区县的相关照片。

  - 如果你的照片遍布天南海北，你可以通过设定省份/城市/区县快速找到你想要的照片。

![People0](/description/people_0.png)

![People1](/description/people_1.png)

![People2](/description/people_2.png)

3. 人物分类

  - 应用会根据图片中是否包含人脸以及人脸的可能归属对图片进行分类。

  - 你可以修改默认名称以便以后更方便的查找。

  - 你还可以通过更复杂的组合条件搜索照片。例如，你可以搜索同时包含了你以及你女（男）朋友的照片。

  - 双击图片可以查看大图。

![Thing](/description/thing.png)

4. 标签分类

  - 在此页面中，你可以通过猫/狗等标签找到你照片中猫猫或者狗狗。

P.S. 此功能尚未实现。

![Search](/description/search.png)

5. 多条件组合搜索

  - 通过组合时间、地点、人脸和标签等搜索条件，你可以进行更为复杂的搜索。

![Import](/description/import.png)

6. 图片导入

  - 在本页面中，你可以选择要导入处理的文件夹。具体说明请参照页面中的使用说明。

![Setting](/description/setting.png)

7. API设置

  - 为了能够解析GPS位置信息，我们需要调用腾讯lbs API。因此，在使用前你需要申请相关密钥并在被页面中进行设置。申请步骤请参照页面中的使用说明。

![About](/description/about.png)

8. 关于页面

  - 在本页你可看到作者及作者公司的简略信息。

## UI functions

1. Date classification

  - Images created/taken in the same day are sorted in the same folder. Double click one folder, you can see all the images of this day.

  - If you want to browser images taken during a certain peroid of date, choose start date and end date above, and push search button. 

2. Place classification

  - Using the location (GPS) information stored in photoes, you can browser photoes of specific city or district.

  - If you have travelled to so many cities that you cann't find your favourite one, don't worry. Search it by choosing province/city/district name listed in combo boxes.

3. People classification

  - Application can sort your photoes according to whether it contains human face or not and who this face belongs to.

  - You can rename default names to make it easier to search.

  - You can search for images by combining double searching conditions. For example, you can search for images that contains you and/or/not your girl/boy friend at the same time.

  - You can browser origin big image by double-click.

4. Thing classification

  - In this page, you can find your doggy or catty by searching corresponding tag.

P.S. This function has not been implemented yet.

5. Search

  - You can use more complicated searching function by combining searching conditions of date/place/people/thing. 

6. Import

  - In this page, you can import and process images after choosing a folder that contains them. There is more detailed information in this page, please read it before using.

7. Setting

  - In order to transform origin GPS information, we need to invoke Tencent lbs API service. So you need to apply for API key and secret key and set them in this page beforing using. Please read application manual in this page.

8. About

  - Some information about author and author's company can be found here.

## 使用说明

安装依赖后运行图形界面：

```bash
pip install -r requirements.txt
python Personal_Moments.py
```

如果你不需要图形界面，也可以直接使用命令行：

```bash
python cli.py sort --input-dir ~/Pictures --date --place  # 整理照片
python cli.py check                                       # 清理失效记录
python cli.py list --category People                      # 列出所有人物
```

"按人物整理"需要额外安装dlib和OpenCV（见`requirements.txt`中的说明）；没有安装时其余功能不受影响。

你如果觉得软件过于丑陋且速度较慢，你还可以直接浏览IMAGE文件夹中已经进行分类整理的图片。

## Instruction Manual

Install the dependencies and start the interface:

```bash
pip install -r requirements.txt
python Personal_Moments.py
```

Everything is also available without the interface:

```bash
python cli.py sort --input-dir ~/Pictures --date --place  # import and sort
python cli.py check                                       # drop stale records
python cli.py list --category People                      # list every person
```

Sorting by people additionally needs dlib and OpenCV, see the note in
`requirements.txt`. The rest of the application works without them.

If the UI is too ugly to you, you can also view image links built in `IMAGE` directory.

## 数据存放位置 / Where the data goes

所有路径都相对于项目根目录，因此可以在任意目录中启动应用；也可以通过环境变量覆盖：

Every path is resolved relative to the project root, so the application can be
started from anywhere. They can also be overridden with environment variables:

| 环境变量 / Variable | 默认值 / Default | 说明 / Meaning |
| :-- | :-- | :-- |
| `PERSONAL_MOMENTS_RECORD_DIR` | `record/` | 数据库与人脸记录 / database and face records |
| `PERSONAL_MOMENTS_OUTPUT_DIR` | `IMAGE/` | 分类后的图片链接 / links to sorted images |
| `PERSONAL_MOMENTS_MODEL_DIR` | `model/` | dlib模型文件 / dlib model files |
| `PERSONAL_MOMENTS_ICON_DIR` | `icon/` | 界面图标 / interface icons |

## 实现细节

1.  对照片进行处理后，所有的相关数据会被写入到本地的数据库文件中（默认record文件夹下的info.db文件）。

2.  对照片进行处理后，默认会在对应的文件夹中创建输入图片的软链接（以减少磁盘空间占用），你也可以选用其他的方式（建立硬链接或者复制等，见`--link-method`）。

3.  处理过的图片会被记录在对应的子表中，因此重复导入同一个文件夹时只会处理新增的照片。

## Implementation Details

1.  After processing image, all related information will be written into local database file (default: info.db file in record directory).

2.  After processing image, an image soft link will be created in corresponding directory in default to reduce harddisk usage. Of course, you can choose other ways （copy or build hard link, see `--link-method`）.

3.  A processed image is recorded in the sub table of its category, so importing the same folder again only looks at the photos that were added since.

## 包依赖 / Package Dependency

必需 / Required: `numpy`, `Pillow`, `PyQt5`, `requests`

仅"按人物整理"需要 / Only needed to sort by people: `dlib`, `opencv-python`

完整的版本要求见`requirements.txt`。

See `requirements.txt` for the exact version requirements.

## 项目结构

| 目录 | 内容 | 是否依赖Qt |
| :-- | :-- | :-- |
| `core/` | 配置、类别注册表、数据库表结构与查询 | 否 |
| `utils/` | EXIF读取、日期计算、GPS解析、人脸识别 | 否 |
| `sorting/` | 整理流程（`pipelines.py`）及其Qt线程封装（`workers.py`） | 仅`workers.py` |
| `gui/` | 数据库会话、控件、页面、主窗口 | 是 |
| `pyui/` | 由Qt设计师生成的布局代码，不要手工修改 | 是 |
| `tests/` | 回归测试 | 仅界面测试 |

`Personal_Moments.py`是图形界面的入口，`cli.py`是命令行入口。因为整理流程不依赖Qt，
所以它可以在没有图形界面的机器上运行，也可以直接被测试调用。

## Project Structure

| Directory | Contents | Needs Qt |
| :-- | :-- | :-- |
| `core/` | configuration, category registry, schema and queries | no |
| `utils/` | EXIF, dates, GPS coordinates, face recognition | no |
| `sorting/` | pipelines (`pipelines.py`) and their Qt wrapper (`workers.py`) | only `workers.py` |
| `gui/` | database session, widgets, pages, main window | yes |
| `pyui/` | layouts generated by Qt Designer, never edited by hand | yes |
| `tests/` | regression tests | interface tests only |

`Personal_Moments.py` is the entry point of the interface and `cli.py` the one of
the command line. Because the pipelines do not depend on Qt they run on a
machine without a display and can be called directly from a test.

## 如何增加一个新的分类

假设你想按拍摄相机整理照片。在`core/categories.py`中增加一个声明并把它加入`CATEGORIES`：

```python
CAMERA = Category(
    name="Camera",                      # 子表名称与界面上的标签
    group_columns=("camera_model",),    # 首页按哪一列分组
    summary_columns=(Column("camera_model", "nvarchar"),
                     Column("image_name_camera", "nvarchar")),
    links=(LinkSpec("Camera", ("camera_model",), "image_name_camera"),),
    renamable=True,
)

CATEGORIES = (DATE, PLACE, PEOPLE, THING, CAMERA)
```

这一处声明会自动带来：`Camera`子表和两个新的列（已有的数据库会通过`ALTER TABLE`升级）、
首页的分组查询、子类查询、重命名、链接路径的推导以及失效记录的清理。

随后在`sorting/pipelines.py`中实现"如何处理一张图片"，并注册到`PIPELINES`中：

```python
class CameraPipeline(SortPipeline):
    category_name = "Camera"

    def process_image(self, image_file):
        model = read_camera_model(image_file)
        if model is None:
            return None                 # 这张图片没有相机信息，不再重复处理
        return {"camera_model": model,
                "image_name_camera": self.create_link(image_file, "Camera", [model])}
```

遍历图片、跳过已处理的图片、写入数据库、上报进度和错误隔离都由`SortPipeline`负责。

如果还需要一个界面页面，在`gui/pages/category.py`中添加对应的首页控件并登记到
`CATEGORY_PAGES`即可，主窗口会自动为它创建页面和按钮。

`tests/test_categories.py`中有一个完整可运行的例子。

## Adding a new category

Say you want to sort photos by the camera that took them. Add one declaration to
`core/categories.py` and put it into `CATEGORIES`:

```python
CAMERA = Category(
    name="Camera",                      # sub table name and UI label
    group_columns=("camera_model",),    # column the index page groups by
    summary_columns=(Column("camera_model", "nvarchar"),
                     Column("image_name_camera", "nvarchar")),
    links=(LinkSpec("Camera", ("camera_model",), "image_name_camera"),),
    renamable=True,
)

CATEGORIES = (DATE, PLACE, PEOPLE, THING, CAMERA)
```

That single declaration brings the `Camera` sub table and the two new columns
(an existing database is upgraded with `ALTER TABLE`), the grouping query behind
the index page, the subclass query, renaming, the derivation of the link paths
and the cleanup of stale records.

Then say how one image is processed in `sorting/pipelines.py` and register the
pipeline in `PIPELINES`:

```python
class CameraPipeline(SortPipeline):
    category_name = "Camera"

    def process_image(self, image_file):
        model = read_camera_model(image_file)
        if model is None:
            return None                 # no camera information, never retried
        return {"camera_model": model,
                "image_name_camera": self.create_link(image_file, "Camera", [model])}
```

Traversing the images, skipping the processed ones, writing the records,
reporting progress and isolating errors are all handled by `SortPipeline`.

If the category also needs a page, add its index widget to
`gui/pages/category.py` and register it in `CATEGORY_PAGES`; the main window
creates the page and its button on its own.

`tests/test_categories.py` contains a complete runnable example.

## 测试 / Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

界面测试通过Qt的offscreen平台插件运行，因此不需要显示器；整个测试套件都不需要dlib
和模型文件。

The interface tests run through the offscreen Qt platform plugin and need no
display. Nothing in the suite requires dlib or the model files.

## 功能规划

1. 标签分类功能

2. 更精准的（亚洲人）人脸分类及动态阈值调节功能

3. QSS界面优化

4. 加载速度优化。

## To Do List

1. Thing classification function

2. More precise face classificatin function on Asian faces, and dynamic threshold adjustment function

3. QSS decoration

4. Loading speed optimization
