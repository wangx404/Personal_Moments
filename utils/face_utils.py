#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Thu May 16 15:25:07 2019
@author: wangxin

人脸检测、人脸特征提取以及人脸特征中心的增量聚类。
Face detection, face feature extraction and the incremental clustering of face
feature centers.

原模块在导入时就加载了三个dlib模型（约30MB），因此只要导入任何一个后端模块就必须
安装dlib并下载模型——连浏览已经整理好的照片也不例外。这里改为惰性加载：只有真正
需要人脸功能时才会加载模型。
The original module loaded three dlib models (about 30 MB) at import time, so
importing any backend module required dlib and the model files to be present,
even just to browse already sorted photos. The models are now loaded lazily,
the first time a face actually has to be processed.
"""

import logging
import os

import numpy as np

from core import config

from .common_utils import load_lines, save_lines

logger = logging.getLogger(__name__)

FEATURE_DIM = config.FEATURE_DIM
# 未命名人脸的占位名称，始终位于特征矩阵的第0行。
# Placeholder name of the unnamed face, always kept in row 0 of the matrix.
PLACEHOLDER_NAME = "MrNobody"

DETECTION_METHODS = ("dlib", "dlib_cnn")

_MODEL_FILES = {
    "cnn_detector": "mmod_human_face_detector.dat",
    "landmark_predictor": "shape_predictor_5_face_landmarks.dat",
    "recognizer": "dlib_face_recognition_resnet_model_v1.dat",
}

# 已加载的模型缓存。
# Cache of the models that have already been loaded.
_models = {}


def _import_dlib():
    """
    导入dlib，并在缺失时给出可操作的错误提示。
    Import dlib, raising an actionable error when it is missing.

    :return: the dlib module
    """
    try:
        import dlib
    except ImportError as error:
        raise ImportError(
            "Sorting by people needs dlib. Install it with "
            "`pip install dlib` (a C++ compiler and CMake are required)."
        ) from error
    return dlib


def _load_model(name):
    """
    加载并缓存一个dlib模型。
    Load a dlib model and cache it.

    :param name: model name, str
    :return: the loaded model
    """
    if name in _models:
        return _models[name]
    dlib = _import_dlib()
    if name == "detector":
        model = dlib.get_frontal_face_detector()
    else:
        model_file = config.model_path(_MODEL_FILES[name])
        if not os.path.exists(model_file):
            raise FileNotFoundError(
                "Model file %s is missing. See model/README.md for where to "
                "get it." % model_file)
        if name == "cnn_detector":
            model = dlib.cnn_face_detection_model_v1(model_file)
        elif name == "landmark_predictor":
            model = dlib.shape_predictor(model_file)
        else:
            model = dlib.face_recognition_model_v1(model_file)
    logger.info("Loaded dlib model %s", name)
    _models[name] = model
    return model


def _detector_for(method):
    """
    获取指定方法对应的人脸检测器。
    Get the face detector of a detection method.

    :param method: face detection method, str
    :return: the detector
    :raises ValueError: when the method is unknown
    """
    if method == "dlib":
        return _load_model("detector")
    if method == "dlib_cnn":
        return _load_model("cnn_detector")
    raise ValueError("Unknown face detection method %r, expected one of %s"
                     % (method, ", ".join(DETECTION_METHODS)))


def _detect_rectangles(img, method, upsample=1):
    """
    检测人脸并统一返回dlib.rectangle列表。
    Detect faces and always return a list of ``dlib.rectangle``.

    :param img: image object, numpy.ndarray
    :param method: face detection method, str
    :param upsample: how many times to upsample before detecting, int
    :return: face rectangles, list
    """
    results = _detector_for(method)(img, upsample)
    if method == "dlib_cnn":
        return [result.rect for result in results]
    return list(results)


def dlib_face_detect(img, method="dlib"):
    """
    使用dlib人脸检测器检测图片中的人脸。
    Detect the faces of an image with a dlib detector.

    dlib_cnn更准确，但在没有GPU时非常慢，因此默认使用正面人脸检测器。
    ``dlib_cnn`` is more accurate but very slow without a GPU, so the frontal
    face detector is the default.

    :param img: image object, numpy.ndarray
    :param method: face detection method, str
    :return: face bounding boxes, list of list/None
    """
    rectangles = _detect_rectangles(img, method)
    if not rectangles:
        return None
    return [[rect.left(), rect.top(), rect.right(), rect.bottom()]
            for rect in rectangles]


def _point2list(point):
    """
    将人脸关键点从专有格式转化为列表形式。
    Transform a landmark point into a plain list.

    :param point: landmark point, dlib.point
    :return: landmark point as [x, y], list
    """
    return [point.x, point.y]


def dlib_facial_landmark_detect(img, face):
    """
    给定一张图片和人脸边框，检测人脸关键点坐标。
    Given an image and a face bounding box, detect the facial landmarks.

    :param img: image object, numpy.ndarray
    :param face: face bounding box, list
    :return: coordinates of left eye, right eye, nose and mouth, tuple of list
    """
    dlib = _import_dlib()
    rectangle = dlib.rectangle(*face)
    landmarks = _load_model("landmark_predictor")(img, rectangle).parts()

    left_eye = _point2list(landmarks[0])
    right_eye = _point2list(landmarks[1])
    nose = _point2list(landmarks[2])
    # dlib.point不支持除法，原代码的(landmarks[3]+landmarks[4])/2会抛出TypeError。
    # dlib.point does not support division, so the original
    # ``(landmarks[3] + landmarks[4]) / 2`` raised a TypeError.
    mouth = [(landmarks[3].x + landmarks[4].x) // 2,
             (landmarks[3].y + landmarks[4].y) // 2]
    return left_eye, right_eye, nose, mouth


def _calculate_face_angle(left_eye, right_eye):
    """
    计算人脸倾斜角度。左倾时为负值，右倾时为正值。
    Calculate the tilt angle of a face: negative when tilted left, positive
    when tilted right.

    原实现在两眼横坐标相同时除以零并返回None，随后的旋转步骤会因为角度为None而失败。
    The original implementation divided by zero when both eyes shared an x
    coordinate and returned None, which then broke the rotation step.

    :param left_eye: left eye coordinate, list
    :param right_eye: right eye coordinate, list
    :return: face tilt angle in degrees, float
    """
    delta_x = right_eye[0] - left_eye[0]
    delta_y = right_eye[1] - left_eye[1]
    return float(np.degrees(np.arctan2(delta_y, delta_x)))


def _crop_face_image(img, face, margin_scale=1.5):
    """
    从原始图像中将带有margin的人脸区域剪裁出来。
    Crop the face area with an extra margin out of the original image.

    :param img: origin image, numpy.ndarray
    :param face: face bounding box, list
    :param margin_scale: margin scale factor, float
    :return: face area image and the shift of the crop relative to the face
        bounding box, (numpy.ndarray, list)
    """
    height, width = img.shape[:2]
    xmin, ymin, xmax, ymax = face
    center_x = (xmin + xmax) / 2.0
    center_y = (ymin + ymax) / 2.0
    half_width = (xmax - xmin) * margin_scale / 2.0
    half_height = (ymax - ymin) * margin_scale / 2.0

    new_xmin = max(0, int(center_x - half_width))
    new_ymin = max(0, int(center_y - half_height))
    new_xmax = min(width, int(center_x + half_width))
    new_ymax = min(height, int(center_y + half_height))

    face_img = img[new_ymin:new_ymax, new_xmin:new_xmax]
    return face_img, [new_xmin - xmin, new_ymin - ymin]


def _calculate_face_center(face, face_shift):
    """
    计算人脸中心在剪裁图片中的位置。
    Calculate the position of the face center inside the cropped image.

    :param face: face bounding box, list
    :param face_shift: shift of the crop relative to the face box, list
    :return: face center inside the cropped area, list
    """
    return [(face[2] - face[0]) / 2.0 - face_shift[0],
            (face[3] - face[1]) / 2.0 - face_shift[1]]


def _rotate_face(face_img, face_center, face_angle, scale=1.0):
    """
    将倾斜的人脸旋转至竖直状态。
    Rotate a tilted face upright.

    :param face_img: face area image, numpy.ndarray
    :param face_center: rotation center, list
    :param face_angle: face tilt angle, float
    :param scale: face scale factor, float
    :return: rotated face image, numpy.ndarray
    """
    import cv2

    height, width = face_img.shape[:2]
    # 新版OpenCV要求旋转中心必须是浮点数元组。
    # Recent OpenCV releases require the center to be a tuple of floats.
    center = (float(face_center[0]), float(face_center[1]))
    matrix = cv2.getRotationMatrix2D(center, face_angle, scale)
    return cv2.warpAffine(face_img, matrix, (width, height))


def extract_face_feature(face_img, method="dlib"):
    """
    计算人脸图片的特征。
    Compute the feature of a face image.

    :param face_img: face image rotated upright, numpy.ndarray
    :param method: face detection method, str
    :return: face feature, numpy.ndarray/None
    """
    rectangles = _detect_rectangles(face_img, method)
    if not rectangles:
        return None
    landmark = _load_model("landmark_predictor")(face_img, rectangles[0])
    feature = _load_model("recognizer").compute_face_descriptor(face_img, landmark)
    return np.array(feature)


def get_face_feature_without_rotation(img, face):
    """
    直接在原始图片上计算人脸特征。
    Compute a face feature directly on the original image.

    :param img: image object, numpy.ndarray
    :param face: face bounding box, list
    :return: face feature, numpy.ndarray
    """
    dlib = _import_dlib()
    landmark = _load_model("landmark_predictor")(img, dlib.rectangle(*face))
    feature = _load_model("recognizer").compute_face_descriptor(img, landmark)
    return np.array(feature)


def get_face_feature(img, face, method="dlib"):
    """
    先将人脸旋转至竖直方向，再计算人脸特征。
    Rotate the face upright and then compute its feature.

    一般而言无需旋转校正也可以计算特征，但校正之后的结果更准确。如果旋转后重新检测不到
    人脸，则退回到直接在原图上计算，避免整张人脸被丢弃。
    A feature can be computed without straightening the face, but the result is
    more accurate afterwards. When the face can no longer be detected in the
    rotated crop, the computation falls back to the original image instead of
    dropping the face altogether.

    :param img: image object, numpy.ndarray
    :param face: face bounding box, list
    :param method: face detection method, str
    :return: face feature, numpy.ndarray
    """
    left_eye, right_eye, _nose, _mouth = dlib_facial_landmark_detect(img, face)
    face_angle = _calculate_face_angle(left_eye, right_eye)
    face_img, face_shift = _crop_face_image(img, face)
    face_center = _calculate_face_center(face, face_shift)
    rotated_face_img = _rotate_face(face_img, face_center, face_angle)
    feature = extract_face_feature(rotated_face_img, method)
    if feature is None:
        logger.debug("No face found after rotation, using the original crop.")
        feature = get_face_feature_without_rotation(img, face)
    return feature


def get_face_features(image_file, method="dlib"):
    """
    检测图片中所有人脸的位置及其特征。
    Detect every face of an image together with its feature.

    :param image_file: image file, str
    :param method: face detection method, str
    :return: face bounding boxes and features, [list, list]/None
    """
    dlib = _import_dlib()
    try:
        img = dlib.load_rgb_image(image_file)
        faces = dlib_face_detect(img, method)
    except Exception as error:
        logger.warning("Error while detecting faces of %s: %s", image_file, error)
        return None
    if faces is None:
        logger.debug("No face in %s", image_file)
        return None

    bboxs = []
    features = []
    for face in faces:
        try:
            feature = get_face_feature(img, face, method)
        except Exception as error:
            logger.warning("Error while computing a face feature of %s: %s",
                           image_file, error)
            continue
        bboxs.append(face)
        features.append(feature)

    if not bboxs:
        logger.debug("No usable face feature in %s", image_file)
        return None
    return [bboxs, features]


# 人脸特征中心、图片计数和人名的持久化。
# Persisting the face feature centers, image counts and names.
def load_feature_centers(csv_file=None):
    """
    从csv文件中加载人脸特征矩阵。
    Load the face feature matrix from a csv file.

    使用ndmin=2保证只有一个人时依然得到二维矩阵，否则后续的索引和拼接都会出错。
    ``ndmin=2`` keeps the result two dimensional even with a single person;
    otherwise every later index and concatenation breaks.

    :param csv_file: csv file containing the feature matrix, str/None
    :return: face feature centers, numpy.ndarray/None
    """
    if csv_file is None:
        csv_file = config.FEATURE_CSV_FILE
    if not os.path.exists(csv_file):
        return None
    centers = np.loadtxt(csv_file, delimiter=",", ndmin=2)
    if centers.size == 0:
        return None
    return centers


def load_face_numbers(txt_file=None):
    """
    从文本文件中加载每张人脸对应的图片数目。
    Load the image count of every face from a text file.

    :param txt_file: txt file, str/None
    :return: face numbers, list
    """
    if txt_file is None:
        txt_file = config.FACE_NUMBER_FILE
    return [int(line) for line in load_lines(txt_file)]


def load_face_names(txt_file=None):
    """
    从文本文件中加载人脸名称。
    Load the face names from a text file.

    :param txt_file: txt file, str/None
    :return: face names, list
    """
    if txt_file is None:
        txt_file = config.FACE_NAME_FILE
    return load_lines(txt_file)


def save_feature_centers(feature_centers, csv_file=None):
    """
    将人脸特征矩阵保存至csv文件中。
    Save the face feature centers into a csv file.

    :param feature_centers: face feature centers, numpy.ndarray
    :param csv_file: csv file, str/None
    :return None:
    """
    if csv_file is None:
        csv_file = config.FEATURE_CSV_FILE
    os.makedirs(os.path.dirname(str(csv_file)) or ".", exist_ok=True)
    np.savetxt(str(csv_file), np.atleast_2d(feature_centers), delimiter=",")


def save_face_numbers(face_numbers, txt_file=None):
    """
    将每张人脸对应的图片数目保存至文本文件中。
    Save the image count of every face into a text file.

    :param face_numbers: face numbers, list
    :param txt_file: txt file, str/None
    :return None:
    """
    if txt_file is None:
        txt_file = config.FACE_NUMBER_FILE
    save_lines(txt_file, face_numbers)


def save_face_names(face_names, txt_file=None):
    """
    将人脸名称保存至文本文件中。
    Save the face names into a text file.

    :param face_names: face names ordered like the feature matrix, list
    :param txt_file: txt file, str/None
    :return None:
    """
    if txt_file is None:
        txt_file = config.FACE_NAME_FILE
    save_lines(txt_file, face_names)


def init_feature_center():
    """
    初始化特征矩阵、人脸数量和人脸名称。
    Initialize the feature matrix, the face counts and the face names.

    第0行是一个占位行，它保证真实人脸的索引从1开始。
    Row 0 is a placeholder that keeps the index of a real face starting at 1.

    :return: feature centers, face numbers and face names,
        (numpy.ndarray, list, list)
    """
    feature_centers = np.zeros(shape=(1, FEATURE_DIM))
    return feature_centers, [0], [PLACEHOLDER_NAME]


def calculate_distance(f_center, feature):
    """
    计算两个特征向量的欧氏距离。
    Calculate the euclidean distance between two feature vectors.

    :param f_center: feature center of one class, numpy.ndarray
    :param feature: feature of one face, numpy.ndarray
    :return: euclidean distance, float
    """
    return float(np.linalg.norm(np.asarray(f_center) - np.asarray(feature)))


def update_feature_center(f_center, f_number, feature):
    """
    使用新的特征对原有的平均特征进行更新。
    Update the average feature of a class with a newly assigned feature.

    :param f_center: feature center of one class, numpy.ndarray
    :param f_number: number of faces already in that class, int
    :param feature: feature of the new face, numpy.ndarray
    :return: updated feature center, numpy.ndarray
    """
    # 占位行的计数为0，此时直接使用新特征，避免除以零。
    # The placeholder row has a count of 0; using the new feature directly
    # avoids a division by zero.
    if f_number <= 0:
        return np.asarray(feature, dtype=float)
    return (np.asarray(f_center) * f_number + np.asarray(feature)) / (f_number + 1)


def add_feature_center(f_centers, f_numbers, f_names, feature):
    """
    增加一个新的人脸类别。
    Add a new face class.

    :param f_centers: face feature centers, numpy.ndarray
    :param f_numbers: face numbers, list
    :param f_names: face names, list
    :param feature: new feature, numpy.ndarray
    :return: updated centers, numbers and names, (numpy.ndarray, list, list)
    """
    feature = np.asarray(feature, dtype=float).reshape((1, -1))
    new_f_centers = np.concatenate((np.atleast_2d(f_centers), feature), axis=0)
    f_numbers = list(f_numbers) + [1]
    f_names = list(f_names) + ["Person_%04d" % len(f_names)]
    return new_f_centers, f_numbers, f_names


def delete_feature_center(f_centers, f_numbers, f_names, f_index):
    """
    删除索引对应的人脸类别。
    Delete the face class at a given index.

    :param f_centers: face feature centers, numpy.ndarray
    :param f_numbers: face numbers, list
    :param f_names: face names, list
    :param f_index: index to delete, int
    :return: updated centers, numbers and names, (numpy.ndarray, list, list)
    """
    new_f_centers = np.delete(f_centers, f_index, axis=0)
    f_numbers = list(f_numbers)
    f_names = list(f_names)
    f_numbers.pop(f_index)
    f_names.pop(f_index)
    return new_f_centers, f_numbers, f_names


def KNN_search(feature_centers, feature, dist_threshold=None):
    """
    在特征矩阵中为新特征查找最相似的类别。
    Find the most similar class of a new feature in the feature matrix.

    距离为欧氏距离（原代码返回的是距离的平方，与KNN_THRESHOLD.md中记录的阈值语义不一致）。
    The distance is the euclidean distance. The original code compared the
    squared distance against the thresholds recorded in KNN_THRESHOLD.md, which
    measure the plain euclidean distance.

    :param feature_centers: face feature centers, numpy.ndarray
    :param feature: feature of an unknown face, numpy.ndarray
    :param dist_threshold: distance threshold, float/None
    :return: whether a class was found and its index, (bool, int/None)
    """
    if dist_threshold is None:
        dist_threshold = config.FACE_DISTANCE_THRESHOLD
    feature_centers = np.atleast_2d(feature_centers)
    if feature_centers.size == 0:
        return False, None
    feature = np.asarray(feature, dtype=float).reshape((1, -1))
    distances = np.linalg.norm(feature_centers - feature, axis=1)
    index = int(distances.argmin())
    if distances[index] < dist_threshold:
        return True, index
    return False, None
