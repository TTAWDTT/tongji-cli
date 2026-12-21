# 从培养方案到选课结果

先确认入学年级、主修专业和目标学期。个人查询使用 `tongji login` 打开的专用浏览器，在学校页面完成登录。公开的 YourTJ 课程目录和评价无需登录。以下使用示例学期，实际操作请换成教务系统已开放的学期。

## 查要求和缺口

- [本科生院培养方案目录](https://jwc.tongji.edu.cn/pyfa/list.htm)按入学年级查询，例如 [2024 级本科培养方案](https://jwc.tongji.edu.cn/2024jbkpyfa/list.htm)。院系另发的方案也要看适用专业和班型，例如[国豪书院 2024 级人工智能（精英班）培养方案](https://ghc.tongji.edu.cn/Chinese/content_menu.jsp?urltype=news.NewsContentUrl&wbtreeid=1212&wbnewsid=4762)。
- 在[教学管理信息系统](https://1.tongji.edu.cn/workbench)的「我的培养 → 我的培养方案」核对本人主方案、次方案及备注。「我的培养计划」显示逐课完成情况。遇到跨专业选修、课程替代、推免衔接或校方统计不一致，请向所在学院核实归属。

```sh
tongji jw schemes list
tongji jw schemes show "$scheme_id"   # 从上一条输出取主方案 ID
tongji jw credits
tongji jw plan --json
tongji jw grades --json
tongji jw notices list --search 选课
tongji calendar terms
```

按模块分别算缺口。将已认定、已出分待认定、在读、下学期已选分开列，同一课程不要重复加分。例如任选要求 13 学分，两门各 2 学分在读、三门各 3 学分已选，只有五门都通过且全部计入任选，预计缺口才为零。用课号核对同名课程。另查零学分实践、必修门数、各模块上限及课程属性。

“四史”指党史、新中国史、改革开放史和社会主义发展史。若主方案要求四史通识，在「个人选课 → 选择课程 → 通识选修课」逐个查看四个模块的「“四史”类」列，核对标记为“是”的课程、校区和教学班。课名不一定含“史”。已修课查「选课网我的成绩」的课程类别和页尾图例。年级规则可能不同，例如[本科生院新生通知](https://bksy.tongji.edu.cn/d5/00/c30359a382208/page.htm)注明 2025 级起《四史新讲》的要求。

## 比较候选班

```sh
term='2025-2026第2学期'
tongji jw courses --term "$term"
tongji jw major-timetable --term "$term" --search 高等数学
tongji jw courses --term "$term" --check-slot '星期二 3-4节 [2-16双],星期五 5节 [1, 3, 7]' --json
```

个人课表给出已排入的班，专业课表供参考。将候选班全部时段按教务格式放入同一个参数。每门已有课的「冲突时段」列出星期、周次和节次的交集。空数组表示未发现重叠，null 表示无法核实，务必看 `status` 和 `errors`。不检查跨校区通勤、考试、先修课、容量或名单限制。查询空课表时先复核学期和登录身份。

## 读 YourTJ 评价

```sh
tongji yourtj pk terms
tongji yourtj pk search --name 高等数学 --campus 四平路校区
tongji yourtj pk detail "$course_code" --term "$calendar_id" --with-reviews
tongji yourtj courses --keyword 高等数学 --with-reviews
tongji yourtj course show "$course_id"
tongji yourtj course reviews "$course_id" --limit 5
tongji yourtj course reviews "$course_id" --offering "$offering_id"
```

PK 用排课目录的学期编号与课程代码。评价用 YourTJ 数字课程 ID，限定开课记录时再传详情中的 offering ID。核对教师、学期、评价数和正文，历史开课的均分只能参考。教务时间、容量和选课结果以学校为准。

也可用 `tongji jw courses --term "$term" --with-reviews --json` 批量对照，可与 `--check-slot` 合用。此开关会将个人课表中的教学班号逐个作为公开查询词发送到 f.yourtj.de，服务方可能据此推断选课组合。默认关闭。不会附带教务登录态、姓名、学号或完整课表。每门只查前 50 条，在本地核对完整班号（含别名）、课名和教师集合。仅唯一匹配时返回 `review_brief`，其中 `course_id` 可继续查正文。评分按社区课程汇总，可能跨学期。未匹配、缺字段或服务异常时保留课表并报告 partial，不能据此推断没有评价。

## 核对结果

先查 `tongji jw enrollment status` 和当期选课通知。可用 `tongji jw enrollment apply "$class_id" --term "$term" --preview` 预检，其中 class_id 是教务新课程序号。本人在学校页面选定校区和班次、保存并检查回执。再用同一学期的 `jw courses` 核对新增班号和原课表。筛选轮结束后重新查询，第一轮保存成功仍可能被筛掉。不要把课表、成绩单或登录文件贴到公开 issue。
