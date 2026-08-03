# 阈值对KNN搜索结果的影响

# How threshold affects KNN searching result

下面的表格显示了阈值和聚类人数之间的关系。

The table below shows the relationship between threshold and number of people of face grouping.

| Threshold | number of people | number of image in each person |
| :--: | :--: | :--: |
| 阈值 | 总人数 | 每个人所拥有的图片数 |
| ground truth | 5 | 36,31,28,5,3 |
| 0.6 | 1 | all |
| 0.5 | 3 | 59,27,7 |
| 0.4 | 4 | 56,30,4,3 |
| 0.3 | 6 | 32,26,26,4,3,2 |
| 0.2 | 16 | 28,24,20,4,3,3,2,1...1 |

从表中我们可以看出，随着阈值的降低，聚类人数越来越多。当阈值在0.3左右时，有着最好的聚类效果。

From the table, we can conclude that the number of people increases as the threshold decreases. With the threshold of 0.3, we can get the best result.

## 关于阈值的单位 / About the unit of the threshold

上表中的阈值使用的是欧氏距离的**平方**（当时的实现没有开方）。现在`KNN_search`直接返回
欧氏距离，因此配置项`FACE_DISTANCE_THRESHOLD`使用的是欧氏距离：表中最优的0.3对应
sqrt(0.3)≈0.55，这也与dlib官方推荐的0.6基本一致。

The thresholds in the table above are **squared** euclidean distances, because
the implementation of the time never took the square root. `KNN_search` now
returns the plain euclidean distance, so the `FACE_DISTANCE_THRESHOLD` setting
is expressed in euclidean distance as well: the best value of the table, 0.3,
corresponds to sqrt(0.3) ~ 0.55, which is also close to the 0.6 recommended by
dlib.
