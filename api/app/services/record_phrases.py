"""학적 기록과, 그 기록으로 만드는 채팅 답에 쓰는 글을 한곳에 모은 표.

한국어 원문이 열쇠이고 영어·중국어는 모두 팀이 옮긴 글이다. 힌디어는 hindi.py에 있다.
중괄호 자리(`{courses}` 같은 것)는 `say`가 채운다. 네 언어의 자리 이름은 같아야 한다(api/tests/test_student_record.py가 견준다).

한국어 문장은 받침에 따라 바뀌는 조사를 과목 이름 바로 뒤에 두지 않는다. 학점·과목·학기처럼 끝 글자가 정해진 단위 뒤에만 둔다.
"""

from collections.abc import Iterable

from app.services.graduation_rules import WORDS as GRADUATION_WORDS
from app.services.localize import Lang, Phrasebook


# 이름표: 축·요건·과목 구분·버튼.
LABELS = Phrasebook({
    **GRADUATION_WORDS.entries(),
    "교양": ("General education", "通识"),
    "교양·MSC": ("General education & MSC", "通识·MSC"),
    "취업진로": ("Career guidance", "就业指导"),
    "평점평균": ("GPA", "平均绩点"),
    "비교과 마일리지": ("Extracurricular mileage", "非学科里程"),
    "총 전공": ("Major credits in total", "专业总学分"),
    "전공선택": ("Elective major", "专业选修"),
    "교양선택": ("General education elective", "通识选修"),
    "MSC": ("MSC", "MSC"),
    "일반선택": ("Free elective", "自由选修"),
    "졸업논문": ("Graduation thesis", "毕业论文"),
    "취업진로교육·진로상담": ("Career education and counseling", "就业教育与职业咨询"),
    "사회봉사1": ("Community Service 1", "社会服务1"),
    "학사경고": ("Academic warning", "学业警告"),
    "필수 교양": ("Required general education", "必修通识课"),
    "BISKIT에서 비교과 찾기": ("Find activities on BISKIT", "在BISKIT查找非学科活动"),
    "컴퓨터공학전공 공지 보기": ("See Computer Engineering notices", "查看计算机工程专业公告"),
    "학생상담센터 열기": ("Open the Student Counseling Center", "打开学生咨询中心"),
    # 근거 이름. 학교 문서를 가리키는 짧은 이름이라 팀이 옮겼다. 조 번호는 student_record.py가 뒤에 붙인다.
    "국립금오공과대학교 학칙": (
        "Kumoh National Institute of Technology, Academic Regulations", "国立金乌工科大学 学则",
    ),
    "국립금오공과대학교 학사운영 규정": (
        "Kumoh National Institute of Technology, Academic Affairs Regulations", "国立金乌工科大学 学务运营规定",
    ),
    # 과목을 묶은 분야, 하고 싶은 일, 책자(408쪽)의 진로 이름(course_fields.py)
    "프로그래밍·알고리즘": ("programming & algorithms", "编程与算法"),
    "웹·앱": ("web & apps", "网页与应用"),
    "수학": ("math", "数学"),
    "시스템·네트워크": ("systems & networks", "系统与网络"),
    "인공지능·그래픽": ("AI & graphics", "人工智能与图形"),
    "프로젝트": ("projects", "项目"),
    "백엔드·서버 개발": ("Backend & server development", "后端与服务器开发"),
    "클라우드 개발": ("Cloud development", "云开发"),
    "임베디드 개발": ("Embedded development", "嵌入式开发"),
    "프론트엔드·웹 개발": ("Frontend & web development", "前端与网页开发"),
    "앱 개발": ("App development", "应用开发"),
    "게임 개발": ("Game development", "游戏开发"),
    "가상현실 개발": ("Virtual reality development", "虚拟现实开发"),
    "인공지능 개발": ("AI development", "人工智能开发"),
    "데이터 분석": ("Data analysis", "数据分析"),
    "보안": ("Security", "信息安全"),
    "풀스택 개발": ("Full-stack development", "全栈开发"),
    "서버개발자": ("server developer", "服务器开发者"),
    "클라우드개발자": ("cloud developer", "云开发者"),
    "임베디드개발자": ("embedded developer", "嵌入式开发者"),
    "프론트엔드개발자": ("frontend developer", "前端开发者"),
    "애플리케이션개발자": ("application developer", "应用开发者"),
    "게임개발자": ("game developer", "游戏开发者"),
    "가상현실개발자": ("virtual reality developer", "虚拟现实开发者"),
    "인공지능개발자": ("AI developer", "人工智能开发者"),
    "데이터사이언티스트": ("data scientist", "数据科学家"),
    "학사 공통 기준": ("Rules for all undergraduates", "本科通用标准"),
    "2025학년도 이후 입학자 기준": ("Rules for students admitted in 2025 or later", "2025学年及以后入学者标准"),
})

# 문장. 열쇠의 {자리}는 say가 채운다.
SENTENCES = Phrasebook({
    # --- 짧은 꼴 ---
    "{label}: {text}": ("{label}: {text}", "{label}：{text}"),
    "제{number}조": ("Article {number}", "第{number}条"),
    "제{number}조의{branch}": ("Article {number}-{branch}", "第{number}条之{branch}"),
    "{year}학년": ("year {year}", "{year}年级"),
    "{progress}, {missing} 부족": ("{progress}, {missing} short", "{progress}，还差{missing}"),
    "{label} {missing}": ("{label} ({missing})", "{label}（差{missing}）"),
    "{label} {progress}": ("{label} {progress}", "{label} {progress}"),
    "{term} {gpa}": ("{term} ({gpa})", "{term}（{gpa}）"),
    "{course}, {term}": ("{course}, {term}", "{course}，{term}"),
    # --- 졸업 요건 전체 ---
    "확인한 졸업 요건을 모두 채웠습니다.": ("All the graduation requirements checked here are met.", "此处核对的毕业要求已全部满足。"),
    "졸업까지 {count}가지가 부족합니다: {list}.": (
        "Still short for graduation ({count}): {list}.", "距离毕业还有{count}项不足：{list}。",
    ),
    "이미 채운 요건: {list}.": ("Already met: {list}.", "已满足：{list}。"),
    "이 기록만으로 판정하지 않은 요건: {list}. 학과에 확인하세요.": (
        "Not checked from this record: {list}. Please ask your department.", "仅凭本记录无法判定：{list}。请向院系确认。",
    ),
    "학점 말고도 남은 요건: {list}.": ("Besides credits, still short: {list}.", "除学分外仍不足：{list}。"),
    # --- 학점 ---
    "졸업까지 {missing}이 남았습니다({progress}).": (
        "You have {missing} left to graduate ({progress}).", "距离毕业还差{missing}（{progress}）。",
    ),
    "졸업에 필요한 {required}을 모두 채웠습니다.": (
        "You have earned all {required} needed to graduate.", "已修满毕业所需的{required}。",
    ),
    "{missing} 남았습니다({progress}).": ("{missing} left ({progress}).", "还差{missing}（{progress}）。"),
    "모두 채웠습니다({progress}).": ("Done ({progress}).", "已全部完成（{progress}）。"),
    "{label} 학점은 {missing} 남았습니다({progress}).": (
        "{label}: {missing} left ({progress}).", "{label}学分还差{missing}（{progress}）。",
    ),
    "{label} 학점은 모두 채웠습니다({progress}).": ("{label}: done ({progress}).", "{label}学分已修满（{progress}）。"),
    "이 가운데 {parts}은 영역이 정해져 있고, 나머지 {rest}은 일반선택 등 어떤 과목으로 채워도 됩니다.": (
        "Set by area: {parts}. The other {rest} can be any courses.",
        "其中{parts}须在指定领域修读，其余{rest}可自由选修。",
    ),
    "정규학기에 최대 {limit}씩 들으면 적어도 {semesters}가 더 필요합니다.": (
        "At up to {limit} per regular semester, this takes at least {semesters}.",
        "正规学期每学期最多修{limit}，至少还需要{semesters}。",
    ),
    "학사경고로 다음 학기가 {cap}으로 제한되면 적어도 {semesters}가 더 필요합니다.": (
        "If the academic warning limits next semester to {cap}, this takes at least {semesters}.",
        "如果因学业警告下学期限修{cap}，至少还需要{semesters}。",
    ),
    # --- 전공 ---
    "총 전공 {total}을 채우거나 심화전공 하나를 채우면 됩니다. 어느 쪽이든 기본전공 {basic}이 함께 필요합니다.": (
        "Earn {total} of major courses in total, or finish one advanced major. Either way you also need {basic} of the core major.",
        "修满专业总学分{total}，或完成一个深化专业即可。无论哪种方式都须同时修满基本专业{basic}。",
    ),
    "아직 듣지 않은 전공 과목 가운데 {courses}부터 확인하세요. 2026학년도 편성표에 전공필수로 표시된 과목입니다.": (
        "Among the major courses you have not taken, check {courses} first. The 2026 course table marks them as required major courses.",
        "在尚未修读的专业课中，请先确认{courses}。2026学年编排表将其标为专业必修。",
    ),
    # --- 필수 과목 ---
    "남은 필수 과목은 {courses}입니다.": ("Required courses left: {courses}.", "剩余必修课：{courses}。"),
    "전공필수는 {missing}이 남았습니다({progress}).": (
        "Required major: {missing} left ({progress}).", "专业必修还剩{missing}（{progress}）。",
    ),
    "전공필수 {required}을 모두 이수했습니다.": ("Required major: all {required} completed.", "专业必修{required}已全部修完。"),
    "다음 학기({term})에는 {courses}부터 신청하세요.": (
        "Next semester ({term}), register for {courses} first.", "下学期（{term}）请先选{courses}。",
    ),
    "듣지 않았거나 F를 받은 필수 과목은 수강신청에서 먼저 신청해야 합니다.": (
        "Required courses you have missed or failed must be registered first.", "未修或不及格的必修课须优先选课。",
    ),
    "재수강": ("Retake", "需重修"),
    "편성 학기가 지난 과목": ("Past their planned semester", "已过编排学期"),
    "앞으로 들을 과목": ("Coming up", "之后修读"),
    "다음 학기({term})에 바로 신청할 수 있는 남은 필수 과목이 없습니다.": (
        "None of your remaining required courses can be taken next semester ({term}).", "剩余必修课中没有下学期（{term}）可以直接选的课程。",
    ),
    "다시 들어야 하는 필수 과목은 {courses}입니다.": ("Required courses to retake: {courses}.", "需要重修的必修课：{courses}。"),
    "다시 들어야 하는 필수 과목은 없습니다.": ("You have no required course to retake.", "没有需要重修的必修课。"),
    "C+ 이하인 과목은 다음과 같습니다.": ("Your courses graded C+ or lower:", "成绩为C+及以下的课程如下："),
    "F를 받았던 과목은 모두 다시 이수했습니다: {courses}.": (
        "You have already retaken and passed every course you failed: {courses}.", "曾不及格的课程均已重修通过：{courses}。",
    ),
    "재수강은 종전 성적이 C+ 이하인 과목만 할 수 있고, 성적은 A0까지 받을 수 있습니다.": (
        "Only courses graded C+ or lower can be retaken, and a retaken course is graded A0 at most.",
        "只有原成绩为C+及以下的课程可以重修，重修成绩最高为A0。",
    ),
    # --- 교양 ---
    "교양선택은 {credits}을 더 고르면 됩니다.": (
        "Take another {credits} of general education electives.", "通识选修还需选{credits}。",
    ),
    # --- 이름을 댄 과목, 기본전공·심화전공, 졸업논문 ---
    "{label} 요건이 아직 남았습니다.": (
        "{label}: you have not met this requirement yet.",
        "{label}的要求尚未满足。",
    ),
    "{label} 요건은 채웠습니다.": (
        "{label}: you have met this requirement.",
        "{label}的要求已满足。",
    ),
    "그 밖에 모자란 요건: {list}.": (
        "Other requirements still short: {list}.",
        "其他尚未满足的要求：{list}。",
    ),
    "그 밖에 확인한 요건은 모두 채웠습니다.": (
        "All the other requirements checked here are met.",
        "此处核对的其他要求均已满足。",
    ),
    "기본전공과 심화전공으로 나누어 보는 기준은 2025학년도 이후 입학자의 것입니다. {year}학년도 입학자는 전공 학점 전체로 봅니다.": (
        "The split into core and advanced major applies to students admitted in 2025 or later. For students admitted in {year}, major credits are counted as a whole.",
        "分为基本专业和深化专业的标准适用于2025学年及以后入学的学生。{year}学年入学的学生按专业总学分计算。",
    ),
    "기본전공은 {missing} 부족합니다({progress}).": (
        "You are {missing} short of the core major ({progress}).",
        "基本专业还差{missing}（{progress}）。",
    ),
    "기본전공 {required}은 채웠습니다.": (
        "You have met the {required} of the core major.",
        "基本专业{required}已修满。",
    ),
    "꼭 들어야 하는 {count} 가운데 {left}이 남았습니다.": (
        "You have {left} left of the {count} you must take.",
        "{count}必修课中还剩{left}。",
    ),
    "들은 과목": (
        "Taken",
        "已修课程",
    ),
    "꼭 들어야 하는데 남은 과목": (
        "Still to take (required)",
        "剩余必修课",
    ),
    "골라 들을 수 있는 과목": (
        "Courses you can choose",
        "可选修的课程",
    ),
    "{progress}, 선택필수 {choice}.": (
        "{progress}; required electives {choice}.",
        "{progress}，限选课{choice}。",
    ),
    "들은 과목: {courses}.": (
        "Taken: {courses}.",
        "已修：{courses}。",
    ),
    "아직 듣지 않은 선택필수: {courses}.": (
        "Required electives not taken yet: {courses}.",
        "尚未修读的限选课：{courses}。",
    ),
    "채운 심화전공: {list}.": (
        "Advanced majors you have completed: {list}.",
        "已完成的深化专业：{list}。",
    ),
    "아직 다 채운 심화전공은 없습니다. 가장 가까운 것은 {label}입니다({progress}).": (
        "You have not completed an advanced major yet. The closest one is {label} ({progress}).",
        "目前还没有完成的深化专业。最接近的是{label}（{progress}）。",
    ),
    "{grade} 성적을 받은 과목: {courses}.": ("Courses graded {grade}: {courses}.", "成绩为{grade}的课程：{courses}。"),
    "{grade} 성적을 받은 과목은 없습니다.": ("You have no courses graded {grade}.", "没有成绩为{grade}的课程。"),
    "{label} 과목 가운데 {grade} 성적을 받은 과목: {courses}.": ("{label} courses graded {grade}: {courses}.", "成绩为{grade}的{label}课程：{courses}。"),
    "{label} 과목 가운데 {grade} 성적을 받은 과목은 없습니다.": ("You have no {label} courses graded {grade}.", "没有成绩为{grade}的{label}课程。"),
    "이 가운데 다시 이수한 과목: {courses}.": ("Of these, you have since passed: {courses}.", "其中已重修通过：{courses}。"),
    "{label} 과목은 이 기록에 없습니다.": (
        "{label}: no courses in this record.",
        "本记录中没有{label}课程。",
    ),
    "이수한 {label} 과목은 {count}, {credits}입니다.": (
        "{label} courses completed: {count}, {credits}.",
        "已修完的{label}课程：{count}，共{credits}。",
    ),
    "지금까지 이수한 학점: {list}.": (
        "Credits completed so far: {list}.",
        "目前已修学分：{list}。",
    ),
    "정규학기에 신청할 수 있는 학점은 최대 {limit}입니다.": (
        "You can register for up to {limit} in a regular semester.",
        "正规学期最多可申请{limit}。",
    ),
    "직전 학기 평점평균이 4.30 이상이거나 직전 학기에 {limit}보다 적게 신청한 경우 등에는 3학점까지 더 신청할 수 있습니다.": (
        "In some cases you can add up to 3 more, for example with a GPA of 4.30 or higher last semester, or if you registered for fewer than {limit} last semester.",
        "上学期平均绩点在4.30以上，或上学期申请少于{limit}等情况，可再多申请3学分。",
    ),
    "한 학기에 {load}씩 들으면 남은 {missing}을 채우는 데 {semesters}가 걸립니다.": (
        "At {load} per semester, completing the remaining {missing} takes {semesters}.",
        "每学期修{load}，修满剩余的{missing}需要{semesters}。",
    ),
    "필수 교양은 모두 이수했습니다.": (
        "You have completed all the required general education courses.",
        "必修通识课已全部修完。",
    ),
    "필수 교양 가운데 남은 과목: {courses}.": (
        "Required general education courses left: {courses}.",
        "尚未修完的必修通识课：{courses}。",
    ),
    "이수한 전공필수 과목: {courses}.": (
        "Required major courses completed: {courses}.",
        "已修完的专业必修课：{courses}。",
    ),
    "편성 학기가 지났는데 아직 이수하지 않은 {label} 과목은 {count}입니다: {courses}.": (
        "{label}, past the planned semester and not completed: {count}. {courses}.",
        "{label}中已过编排学期但尚未修完的课程有{count}：{courses}。",
    ),
    "편성 학기가 지났는데 아직 이수하지 않은 {label} 과목은 없습니다.": (
        "{label}: nothing is past its planned semester.",
        "{label}中没有已过编排学期却未修完的课程。",
    ),
    "{courses} 과목을 다시 들어 {grade}를 받으면 전체 평점평균이 {gpa}에서 {after}까지 오릅니다.": (
        "Retaking {courses} and getting {grade} would raise your GPA from {gpa} to {after}.",
        "重修{courses}并取得{grade}，总平均绩点可从{gpa}提高到{after}。",
    ),
    "한 학기 평점평균이 {threshold} 이상이면 그 학기에는 학사경고를 받지 않습니다.": (
        "With a semester GPA of {threshold} or higher, you do not get an academic warning for that semester.",
        "学期平均绩点达到{threshold}以上，该学期就不会受到学业警告。",
    ),
    "{semesters} 안에는 남은 학점을 다 채울 수 없습니다.": ("That cannot be done within {semesters}.", "{semesters}内无法修满。"),
    "학점만 보면 {semesters} 안에 채울 수 있습니다.": ("By credits alone, {semesters} is enough.", "仅从学分看，{semesters}内可以修满。"),
    "{label} 과목만 세면": ("Counting only {label} courses:", "只计算{label}课程，"),
    "{goal} 이상입니다.": ("That is {goal} or higher.", "已达到{goal}以上。"),
    "{goal}에는 못 미칩니다.": ("That is below {goal}.", "未达到{goal}。"),
    "남은 {label} {credits}에서 평균 {need} 이상을 받으면 {goal} 이상이 됩니다.": (
        "An average of {need} or higher in the remaining {label} courses ({credits}) would bring it to {goal} or higher.", "剩余{label}课程（{credits}）平均达到{need}以上，即可达到{goal}以上。",
    ),
    "남은 {label} {credits}에서 모두 A+를 받아도 {most}입니다.": (
        "Even with an A+ in all the remaining {label} courses ({credits}), it would be {most}.", "即使剩余{label}课程（{credits}）全部拿A+，也只有{most}。",
    ),
    "F를 받은 필수 과목은 그 안에서 다시 듣고 재수강 성적은 {grade}까지로 보았습니다: {courses}.": (
        "The required courses with an F ({courses}) are counted as retaken within those credits, with {grade} as the highest retake grade.",
        "获得F的必修课（{courses}）按在这些学分内重修计算，重修成绩最高按{grade}计。",
    ),
    "{term}에 이수한 {label} 학점은 {credits}입니다.": ("{label} credits completed in {term}: {credits}.", "{term}修得的{label}学分：{credits}。"),
    "{semesters} 동안 {total}을 이수해서, 한 학기에 평균 {average}학점입니다.": (
        "You completed {total} over {semesters}, an average of {average} credits per semester.", "{semesters}共修得{total}，平均每学期{average}学分。",
    ),
    "이수한 과목은 {count}, {credits}입니다.": ("Completed so far: {count}, {credits}.", "已修完{count}，共{credits}。"),
    "{year}학년": ("Year {year}", "{year}年级"),
    "F를 받아 이수한 것으로 세지 않은 과목: {courses}.": ("Not counted because of an F: {courses}.", "因成绩为F而未计入的课程：{courses}。"),
    "이 과목들은 이미 이수한 것으로 세므로, 졸업하려고 꼭 다시 들을 필요는 없습니다.": (
        "These courses already count as completed, so you do not have to retake them to graduate.",
        "这些课程已计为修完，毕业并不要求重修。",
    ),
    "재수강한 성적이고, 처음 성적은 {grade}였습니다({term}).": (
        "This is the grade after a retake; the first grade was {grade} ({term}).",
        "这是重修后的成绩，最初的成绩为{grade}（{term}）。",
    ),
    "{course}: 들은 기록이 없습니다.": (
        "{course}: there is no record that you have taken it.",
        "{course}：没有修读记录。",
    ),
    "2026학년도 편성표에는 {kind}, {planned} 과목으로 나옵니다.": (
        "The 2026 course table lists it as: {kind}, {planned}.",
        "2026学年课程编排表中为{kind}，{planned}。",
    ),
    "{kind} 과목이라 졸업하려면 들어야 합니다({planned} 편성).": (
        "It is a required course ({kind}), so you must take it to graduate (planned for {planned}).",
        "属于{kind}，毕业必须修读（编排在{planned}）。",
    ),
    "{kind} 과목이라 꼭 들어야 하는 것은 아닙니다({planned} 편성).": (
        "It is an elective ({kind}), so it is not mandatory (planned for {planned}).",
        "属于{kind}，并非必须修读（编排在{planned}）。",
    ),
    "먼저 들어야 하는 과목은 {course}이고, 이미 이수했습니다.": (
        "Its prerequisite is {course}, which you have already completed.",
        "先修课程为{course}，你已修完。",
    ),
    "먼저 들어야 하는 과목은 {course}이고, 아직 이수하지 않았습니다.": (
        "Its prerequisite is {course}, which you have not completed yet.",
        "先修课程为{course}，你尚未修完。",
    ),
    "{course}: 다음 학기({term})에 들을 수 있습니다.": (
        "{course}: you can take it next semester ({term}).",
        "{course}：下学期（{term}）可以修读。",
    ),
    "{course}: 다음 학기({term})에는 권하지 않습니다.": (
        "{course}: not recommended for next semester ({term}).",
        "{course}：不建议下学期（{term}）修读。",
    ),
    "편성표에서 {semester}학기에 여는 과목입니다.": (
        "The course table offers it in semester {semester}.",
        "课程编排表中在第{semester}学期开设。",
    ),
    "편성표에서 {year}학년 과목이라 아직 이릅니다.": (
        "The course table plans it for year {year}, so it is still early.",
        "课程编排表中为{year}年级课程，现在修读为时尚早。",
    ),
    "선수과목표에 먼저 들어야 한다고 적힌 과목은 없습니다.": (
        "The prerequisite table lists no course you must take before it.",
        "先修课程表中没有规定必须先修的课程。",
    ),
    "다음 학기({term})에 들을 수 있습니다.": (
        "You can take it next semester ({term}).",
        "下学期（{term}）可以修读。",
    ),
    "F라서 이수한 것으로 세지 않습니다. 졸업하려면 다시 들어야 합니다.": (
        "An F does not count as completed. You must retake it to graduate.",
        "成绩为F，不计为修完。毕业前必须重修。",
    ),
    "F라서 이수한 것으로 세지 않습니다.": (
        "An F does not count as completed.",
        "成绩为F，不计为修完。",
    ),
    "이미 이수한 과목이라 졸업하려고 꼭 다시 들을 필요는 없습니다. C+ 이하라서 원하면 재수강할 수 있습니다.": (
        "You have already completed it, so you do not have to retake it to graduate. Because the grade is C+ or lower, you may retake it if you want.",
        "该课程已修完，毕业并不要求重修。成绩为C+及以下，愿意的话可以重修。",
    ),
    "이미 이수한 과목이고, C+보다 높아서 재수강할 수 없습니다.": (
        "You have already completed it, and because the grade is above C+, you cannot retake it.",
        "该课程已修完，成绩高于C+，不能重修。",
    ),
    "이미 이수한 과목입니다.": (
        "You have already completed it.",
        "该课程已修完。",
    ),
    # --- 취업진로 ---
    "{years} 진로상담 기록이 없습니다.": ("There is no career counseling record for {years}.", "没有{years}的职业咨询记录。"),
    "취업진로교육 기록이 없는 학기: {terms}.": ("Semesters without career education: {terms}.", "没有就业教育记录的学期：{terms}。"),
    "신청 방법은 학과에 확인하세요.": ("Ask your department how to apply.", "申请方法请向院系确认。"),
    "진로상담은 {missing} 부족합니다({progress}).": (
        "You are {missing} short of the career counseling requirement ({progress}).", "职业咨询还差{missing}（{progress}）。",
    ),
    "진로상담은 {required}를 모두 채웠습니다.": ("You have completed all {required} of career counseling.", "职业咨询{required}已全部完成。"),
    "취업진로교육은 {missing} 부족합니다({progress}).": (
        "You are {missing} short of the career education requirement ({progress}).", "就业教育还差{missing}（{progress}）。",
    ),
    "취업진로교육은 {required}를 모두 채웠습니다.": ("You have completed all {required} of career education.", "就业教育{required}已全部完成。"),
    "진로상담과 취업진로교육을 몇 번 했는지는 이 기록에 없습니다. 학과에 확인하세요.": (
        "This record does not show how many career counseling or career education sessions you have completed. Check with your department.",
        "此记录中没有职业咨询和就业教育的次数。请向院系确认。",
    ),
    "지도교수 상담 2회는 {since}학년도 신입생부터 졸업 요건입니다. {year}학년도에 입학한 학생에게는 적용되지 않습니다.": (
        "The 2 sessions of advisor counseling are a graduation requirement for new students from {since}. They do not apply to students admitted in {year}.",
        "指导教授咨询2次自{since}学年新生起才是毕业要求，不适用于{year}学年入学的学生。",
    ),
    "지도교수 상담을 몇 번 받았는지는 이 기록에 없습니다.": (
        "This record does not show how many advisor counseling sessions you have had.", "此记录中没有指导教授咨询的次数。",
    ),
    # --- 비교과 ---
    "비교과 마일리지가 {missing} 부족합니다({progress}).": (
        "You are {missing} short of the extracurricular mileage ({progress}).", "非学科里程还差{missing}（{progress}）。",
    ),
    "비교과 마일리지 {required}을 모두 채웠습니다.": (
        "You have met the extracurricular mileage of {required}.", "非学科里程{required}已满足。",
    ),
    "2024학년도까지 입학한 학생의 기준은 2025년 3월 1일에 남아 있던 {semesters}에 학기마다 {points}입니다.": (
        "For students admitted by 2024, the requirement is {points} for each of the {semesters} left on March 1, 2025.",
        "2024学年及以前入学者的标准为：以2025年3月1日剩余的{semesters}计，每学期{points}。",
    ),
    "BISKIT에서 비교과 프로그램을 이수하거나 자기주도활동을 인정받아 채웁니다.": (
        "Complete programs on BISKIT or have self-directed activities approved.", "可在BISKIT完成非学科项目，或申请认定自主活动。",
    ),
    "남은 {semesters} 동안 학기마다 {points}씩 모으면 됩니다.": (
        "That is {points} each semester over the {semesters} left.", "在剩余{semesters}内，每学期需积累{points}。",
    ),
    "비교과 기준을 채우지 못하면 졸업이 아니라 수료로 처리됩니다.": (
        "Without it, you receive a certificate of completion instead of graduating.", "未达到非学科标准时按结业处理，不能毕业。",
    ),
    # --- 평점평균 ---
    "전체 평점평균은 {gpa}입니다({scale} 만점).": (
        "Your cumulative GPA is {gpa} (out of {scale}).", "总平均绩点为{gpa}（满分{scale}）。",
    ),
    "졸업 기준({required} 이상)을 채웠습니다.": ("That meets the graduation minimum of {required}.", "已达到毕业标准（不低于{required}）。"),
    "졸업 기준 {required}보다 {missing} 낮습니다.": (
        "That is {missing} below the graduation minimum of {required}.", "比毕业标准{required}低{missing}。",
    ),
    "졸업하려면 전 학년 평점평균이 {required} 이상이어야 합니다.": (
        "You need a cumulative GPA of at least {required} to graduate.", "毕业要求总平均绩点不低于{required}。",
    ),
    "F를 받은 {courses}에서 {grade}를 받으면 전체 평점평균이 {after}까지 오릅니다(다른 성적이 그대로일 때).": (
        "If you retake {courses} and earn {grade}, your cumulative GPA rises to {after} (other grades unchanged).",
        "重修{courses}并取得{grade}，总平均绩点可升至{after}（其他成绩不变时）。",
    ),
    "F로 남은 과목: {courses}.": ("Courses left at F: {courses}.", "仍为F的课程：{courses}。"),
    "재수강하면 종전 성적을 취소할 수 있습니다.": ("When you retake a course, its old grade can be cancelled.", "重修后可以取消原成绩。"),
    "{value} ({credits})": ("{value} ({credits})", "{value}（{credits}）"),
    "{value} ({credits}) · 학사경고": ("{value} ({credits}) · academic warning", "{value}（{credits}）· 学业警告"),
    "{value} ({credits}) · 재수강": ("{value} ({credits}) · retake", "{value}（{credits}）· 重修"),
    "{value} ({credits}) · 재수강으로 취소됨": ("{value} ({credits}) · replaced by a retake", "{value}（{credits}）· 已因重修取消"),
    "{term} 평점평균은 {gpa}입니다.": ("{term}: your GPA is {gpa}.", "{term}的平均绩点为{gpa}。"),
    "기준 {threshold}보다 낮아 학사경고를 받은 학기입니다.": (
        "That is below {threshold}, so you received an academic warning.", "低于标准{threshold}，该学期受到学业警告。",
    ),
    "{term}에 들은 과목이 이 기록에 없습니다.": ("{term}: no courses in this record.", "本记录中没有{term}的课程。"),
    "{course} 성적은 {grade}입니다({term}).": ("Your grade for {course} is {grade} ({term}).", "{course}的成绩为{grade}（{term}）。"),
    # --- 졸업논문 ---
    "졸업논문이나 졸업과제에 합격해야 합니다. 심사 일정은 학과 공지에서 확인하세요.": (
        "You must pass a graduation thesis or project. Check the department notices for the review schedule.",
        "须通过毕业论文或毕业设计。审查日程请查看院系公告。",
    ),
    # --- 학사경고 ---
    "지금 학사경고 상태입니다. 통산 {total}회, 연속 {streak}회입니다.": (
        "You are on academic warning now (total {total}, in a row {streak}).", "目前处于学业警告状态：累计{total}次，连续{streak}次。",
    ),
    "지금은 학사경고 상태가 아닙니다. 앞서 통산 {total}회 받았습니다.": (
        "You are not on academic warning now, but you have {total} on record.", "目前不处于学业警告状态，此前累计{total}次。",
    ),
    "학사경고를 받은 학기가 없습니다.": ("You have no academic warning on record.", "没有学业警告记录。"),
    "받은 학기: {terms}. 한 학기 평점평균이 {threshold} 미만이면 받습니다.": (
        "Given for: {terms}. A semester GPA below {threshold} brings a warning.", "所在学期：{terms}。单学期平均绩点低于{threshold}即受警告。",
    ),
    "학기별 평점평균이 모두 기준 {threshold} 이상입니다. 가장 낮은 학기는 {term}, {gpa}입니다.": (
        "Every semester GPA is at or above {threshold}. The lowest is {gpa} ({term}).",
        "各学期平均绩点均不低于{threshold}，最低的是{term}，为{gpa}。",
    ),
    "학사경고가 연속 {streak}회라서 다음 학기({term}) 수강신청이 최대 {cap}으로 제한될 수 있습니다.": (
        "With {streak} academic warnings in a row, registration for next semester ({term}) can be limited to {cap}.",
        "因连续{streak}次学业警告，下学期（{term}）选课可能被限制为最多{cap}。",
    ),
    "학사경고를 {left}회 더 받으면 통산 {limit}회가 되어 제적됩니다.": (
        "At {limit} warnings in total you are dismissed, {left} more than now.", "再受{left}次学业警告，累计达到{limit}次将被除籍。",
    ),
    "한 학기 평점평균이 {threshold} 이상이면 학사경고가 늘지 않습니다.": (
        "A semester GPA of {threshold} or higher adds no new warning.", "单学期平均绩点达到{threshold}及以上，就不会再增加学业警告。",
    ),
    "성적 확정일부터 수강신청 전날까지 학생상담센터(학생회관 202호)나 AX교수학습센터에서 한 번 이상 상담받아야 합니다.": (
        "Between the day grades are finalized and the day before course registration, you must attend at least one session at the "
        "Student Counseling Center (Student Union, Room 202) or the AX Center for Teaching and Learning.",
        "自成绩确定之日起至选课前一天，须在学生咨询中心（学生会馆202室）或 AX 教学学习中心接受至少一次咨询。",
    ),
    "재수강으로 성적을 올려도 이미 받은 학사경고는 취소되지 않습니다.": (
        "Raising your grades by retaking courses does not cancel a warning already given.", "重修提高成绩后，已受的学业警告也不会取消。",
    ),
    # --- 콕 집어 물은 것에 먼저 하는 답(record_lead.py) ---
    "졸업하려면 모두 {required}을 이수해야 합니다.": ("You need {required} in total to graduate.", "毕业总共需要修满{required}。"),
    "졸업하려면 {label} {required}을 이수해야 합니다.": ("{label}: you need {required} in total to graduate.", "{label}：毕业总共需要修满{required}。"),
    "한 번에 여덟 가지까지 답합니다. 나머지는 따로 보내 주세요.": ("One answer covers up to eight questions. Please send the rest separately.", "一次最多回答八个问题，其余的请另行发送。"),
    "졸업하려면 전체 평점평균이 {minimum} 이상이어야 합니다.": ("You need a cumulative GPA of at least {minimum} to graduate.", "毕业要求总平均绩点不低于{minimum}。"),
    "한 학기 평점평균이 {threshold} 미만이면 학사경고를 받습니다.": ("A semester GPA below {threshold} brings an academic warning.", "单学期平均绩点低于{threshold}即受学业警告。"),
    "{grade} 성적을 받은 과목은 재수강할 수 있습니다.": ("A course with a {grade} can be retaken.", "成绩为{grade}的课程可以重修。"),
    "{grade} 성적을 받은 과목은 재수강할 수 없습니다.": ("A course with a {grade} cannot be retaken.", "成绩为{grade}的课程不能重修。"),
    "채운 비율: {list}.": ("Completed so far: {list}.", "完成比例：{list}。"),
    "{year}학년도": (
        "Academic year {year}",
        "{year}学年",
    ),
    "F를 받은 과목이나 나중에 재수강한 과목까지 세면 {credits}을 들었습니다.": (
        "Counting courses with an F or retaken later, you took {credits}.",
        "算上成绩为F或之后重修的课程，共修读{credits}。",
    ),
    "한 학기에 가장 많이 들은 것은 {credits}입니다({terms}).": (
        "The most you took in one semester is {credits} ({terms}).",
        "单学期修读最多的是{credits}（{terms}）。",
    ),
    "가장 적게 들은 것은 {credits}입니다({terms}).": (
        "The least is {credits} ({terms}).",
        "最少的是{credits}（{terms}）。",
    ),
    "{term}에 이수한 과목: {courses}.": (
        "Courses completed in {term}: {courses}.",
        "{term}修完的课程：{courses}。",
    ),
    "F를 받은 기록이 없습니다.": (
        "You have no F on record.",
        "记录中没有得过F。",
    ),
    "지금까지 {count}를 다녔습니다({first}부터 {last}까지).": (
        "You have completed {count} so far ({first} to {last}).",
        "到目前为止已就读{count}（{first}至{last}）。",
    ),
    "남은 {missing}을 {semesters}로 나누면 한 학기에 {each}씩입니다.": (
        "Spread over {semesters}, the remaining {missing} come to {each} a semester.",
        "剩余{missing}分到{semesters}，每学期{each}。",
    ),
    "한 학기에 들을 수 있는 {limit}을 넘어서, 그 안에는 채울 수 없습니다.": (
        "That is over the limit of {limit} a semester, so it cannot be done in that time.",
        "超过每学期上限{limit}，无法在此期间修满。",
    ),
    "남은 {missing}은 3학점 과목으로 치면 {count}입니다.": (
        "The remaining {missing} equal {count} of 3 credits each.",
        "剩余{missing}按3学分的课程计算为{count}课。",
    ),
    "그때 들었지만 나중에 재수강한 과목: {courses}.": (
        "Taken then but retaken later: {courses}.",
        "当时修读、之后重修的课程：{courses}。",
    ),
    "{label} {credits}({percent}%)": (
        "{label} {credits} ({percent}%)",
        "{label}{credits}（{percent}%）",
    ),
    "이수한 {total} 가운데: {list}.": (
        "Of the {total} you have completed: {list}.",
        "在已修得的{total}中：{list}。",
    ),
    "{later} 평점평균은 {gpa}이고, {earlier} {before}보다 {gap} 높습니다.": (
        "GPA for {later} is {gpa}, which is {gap} higher than {before} in {earlier}.",
        "{later}的平均绩点为{gpa}，比{earlier}的{before}高{gap}。",
    ),
    "{later} 평점평균은 {gpa}이고, {earlier} {before}보다 {gap} 낮습니다.": (
        "GPA for {later} is {gpa}, which is {gap} lower than {before} in {earlier}.",
        "{later}的平均绩点为{gpa}，比{earlier}的{before}低{gap}。",
    ),
    "{later} 평점평균은 {gpa}이고, {earlier}에도 같았습니다.": (
        "GPA for {later} is {gpa}, the same as in {earlier}.",
        "{later}的平均绩点为{gpa}，与{earlier}相同。",
    ),
    "{label} {gpa}": (
        "{label} {gpa}",
        "{label}{gpa}",
    ),
    "영역별 평점평균: {list}.": (
        "GPA by area: {list}.",
        "各领域平均绩点：{list}。",
    ),
    "{label} 과목만 세면 평점평균은 {gpa}입니다(F를 받은 {failed}까지 {credits}으로 계산).": (
        "Counting only {label} courses, your GPA is {gpa} ({credits}, including {failed} with an F).",
        "只计算{label}课程，平均绩点为{gpa}（按{credits}计算，其中{failed}成绩为F）。",
    ),
    "참고로 이 요건은 기록에 아직 남아 있습니다: {list}.": (
        "Note that your record still shows these as unmet: {list}.",
        "另外，记录显示以下要求尚未满足：{list}。",
    ),
    "함께 물으신 다른 것은 이 답에 넣지 못했습니다. 그 물음만 따로 보내 주세요.": (
        "This answer covers only your own record. Please send the other question separately.",
        "本回答只包含您本人的记录。其他问题请单独发送。",
    ),
    "사회봉사1을 했는지는 이 기록에 없습니다.": (
        "This record does not show whether you completed Community Service 1.", "本记录中没有社会服务1的完成情况。",
    ),
    "{label} 과목만 세면 평점평균은 {gpa}입니다({credits}).": (
        "Counting only {label} courses, your GPA is {gpa} ({credits}).",
        "只计算{label}课程，平均绩点为{gpa}（{credits}）。",
    ),
    "{courses} 성적이 {grade}로 같습니다.": (
        "{courses} have the same grade ({grade}).",
        "{courses}的成绩相同（{grade}）。",
    ),
    "성적이 더 높은 과목은 {courses}입니다({grade}).": (
        "The higher grade is in {courses} ({grade}).",
        "成绩更高的课程是{courses}（{grade}）。",
    ),
    "{grade} 성적을 받은 과목은 모두 {count}입니다.": (
        "Courses with {grade}: {count} in total.",
        "成绩为{grade}的课程共{count}。",
    ),
    "평점평균이 {goal} 이상인 학기: {terms}.": (
        "Semesters with a GPA of {goal} or higher: {terms}.",
        "平均绩点达到{goal}的学期：{terms}。",
    ),
    "평점평균이 {goal} 이상인 학기는 없습니다.": (
        "No semester has a GPA of {goal} or higher.",
        "没有平均绩点达到{goal}的学期。",
    ),
    "전체 평점평균은 {gpa}이고, {goal}에는 못 미칩니다.": (
        "Your cumulative GPA is {gpa}, below {goal}.",
        "总平均绩点为{gpa}，未达到{goal}。",
    ),
    "휴학한 기간은 이 기록에 없어서 학기 순서대로 견줍니다.": (
        "This record does not show leave periods, so the semesters are compared in order.",
        "此记录中没有休学期间，因此按学期顺序比较。",
    ),
    "지금까지 기록된 비교과 마일리지는 {points}입니다.": (
        "Extracurricular mileage recorded so far: {points}.",
        "到目前为止记录的非学科里程为{points}。",
    ),
    "활동마다 몇 점이 반영됐는지는 이 기록에 없으니 BISKIT에서 확인하세요.": (
        "This record does not show points per activity, so check BISKIT.",
        "此记录中没有每项活动的分数，请在BISKIT确认。",
    ),
    "들은 심화전공 과목 수: {list}.": (
        "Advanced major courses taken: {list}.",
        "已修深化专业课程数：{list}。",
    ),
    "심화전공마다 남은 학점: {list}.": (
        "Credits left for each advanced major: {list}.",
        "各深化专业剩余学分：{list}。",
    ),
    "{term}에 이수한 과목은 {count}, {credits}입니다.": (
        "You completed {count} ({credits}) in {term}.",
        "{term}修完{count}，共{credits}。",
    ),
    "졸업 학점으로 보면 {percent}%를 채웠습니다({progress}).": (
        "By credits, you are {percent}% of the way to graduation ({progress}).",
        "按学分计算，已完成{percent}%（{progress}）。",
    ),
    "{term}에 이수한 학점은 {credits}입니다.": (
        "Credits completed in {term}: {credits}.",
        "{term}修得的学分：{credits}。",
    ),
    "지금까지 이수한 {label} 학점은 {credits}입니다.": (
        "{label} credits completed so far: {credits}.",
        "到目前为止修得的{label}学分：{credits}。",
    ),
    "지금까지 이수한 학점은 모두 {credits}입니다. F를 받은 과목은 세지 않았습니다.": (
        "You have completed {credits} so far. Courses with an F are not counted.",
        "到目前为止共修得{credits}，成绩为F的课程不计算在内。",
    ),
    "학기마다 이수한 학점은 다음과 같습니다.": (
        "Credits completed in each semester:",
        "各学期修得的学分如下：",
    ),
    "{more}을 모두 이수하면 {total}이 되고, 졸업까지 {left}이 남습니다.": (
        "If you complete all {more}, you will have {total}, with {left} left to graduate.",
        "如果{more}全部修完，总计{total}，距离毕业还差{left}。",
    ),
    "{more}을 모두 이수하면 {total}이 되어 졸업 학점을 채웁니다.": (
        "If you complete all {more}, you will have {total}, which meets the credits needed to graduate.",
        "如果{more}全部修完，总计{total}，即可满足毕业学分。",
    ),
    "{label}: 기준 {required}보다 {over} 더 들었습니다.": (
        "{label}: {over} more than the required {required}.",
        "{label}：比标准{required}多修了{over}。",
    ),
    "{label}: 기준 {required}을 넘겨 들은 학점은 없습니다.": (
        "{label}: nothing beyond the required {required}.",
        "{label}：没有超出标准{required}的学分。",
    ),
    "다른 학생의 기록은 볼 수 없습니다.": (
        "Other students' records cannot be seen here.",
        "无法查看其他学生的记录。",
    ),
    "4년에 고르게 나누면 지금까지 {expected}이고, 실제로는 {earned}이라 {gap} 적습니다.": (
        "Spread evenly over four years, you would have {expected} by now. You have {earned}, which is {gap} fewer.",
        "按四年平均计算，目前应为{expected}，实际为{earned}，少{gap}。",
    ),
    "4년에 고르게 나누면 지금까지 {expected}이고, 실제로는 {earned}이라 {gap} 많습니다.": (
        "Spread evenly over four years, you would have {expected} by now. You have {earned}, which is {gap} more.",
        "按四年平均计算，目前应为{expected}，实际为{earned}，多{gap}。",
    ),
    "4년에 고르게 나누면 지금까지 {expected}이고, 실제로도 {earned}입니다.": (
        "Spread evenly over four years, you would have {expected} by now, and you have {earned}.",
        "按四年平均计算，目前应为{expected}，实际也是{earned}。",
    ),
    "졸업 학점은 다 채워서 학점 때문에 더 다녀야 할 학기는 없습니다.": (
        "You have all the credits you need, so no more semesters are needed for credits.",
        "毕业学分已修满，不需要再为学分多读学期。",
    ),
    "남은 {missing}을 채우려면 적어도 {semesters}를 더 다녀야 합니다(한 학기 최대 {limit}).": (
        "The remaining {missing} will take at least {semesters} more (up to {limit} a semester).",
        "剩余{missing}至少还需要{semesters}（每学期最多{limit}）。",
    ),
    "학점만 보면 4년 안에 졸업할 수 있습니다.": (
        "By credits alone, you can graduate within four years.",
        "仅从学分看，可以在四年内毕业。",
    ),
    "4년 안에 졸업하기는 어렵습니다.": (
        "Graduating within four years will be hard.",
        "很难在四年内毕业。",
    ),
    "가장 많이 남은 요건: {label}, {missing} 부족({progress}).": (
        "The biggest gap: {label}, {missing} short ({progress}).",
        "缺口最大的要求：{label}，还差{missing}（{progress}）。",
    ),
    "아직 다 채운 요건은 없습니다.": (
        "No requirement is fully met yet.",
        "目前还没有完全满足的要求。",
    ),
    "학점 말고 모자란 요건은 없습니다.": (
        "Nothing is missing besides credits.",
        "除学分外没有其他不足。",
    ),
    "기본전공은 어떤 심화전공을 고르든 꼭 채워야 합니다.": (
        "The core major is required whichever advanced major you choose.",
        "无论选择哪个深化专业，都必须修满基本专业。",
    ),
    "{term} 전공필수 가운데 남은 과목: {courses}.": (
        "Required major courses of {term} still to take: {courses}.",
        "{term}专业必修中尚未修完的课程：{courses}。",
    ),
    "{term} 전공필수는 모두 이수했습니다.": (
        "All the required major courses of {term} are done.",
        "{term}的专业必修课已全部修完。",
    ),
    "2026학년도 편성표의 전공 과목 가운데 이수하지 않은 과목: {courses}.": (
        "Major courses in the 2026 course table you have not completed: {courses}.",
        "2026学年课程表的专业课中尚未修完的课程：{courses}。",
    ),
    "2026학년도 편성표의 {term} 전공 과목 가운데 이수하지 않은 과목: {courses}.": (
        "Major courses of {term} in the 2026 course table you have not completed: {courses}.",
        "2026学年课程表的{term}专业课中尚未修完的课程：{courses}。",
    ),
    "2026학년도 편성표의 {term} 전공 과목은 모두 이수했습니다.": (
        "You have completed every major course of {term} in the 2026 course table.",
        "2026学年课程表中{term}的专业课已全部修完。",
    ),
    "{term} 과목 가운데": (
        "Among {term} courses:",
        "{term}课程中，",
    ),
    "성적이 가장 좋은 과목은 {courses}입니다({grade}).": (
        "Your best grade is in {courses} ({grade}).",
        "成绩最好的课程是{courses}（{grade}）。",
    ),
    "성적이 가장 낮은 과목은 {courses}입니다({grade}).": (
        "Your lowest grade is in {courses} ({grade}).",
        "成绩最低的课程是{courses}（{grade}）。",
    ),
    "성적이 가장 좋은 과목은 {grade}를 받은 {count}이고, 그 가운데 몇 개는 {courses}입니다.": (
        "Your best grade is {grade}, in {count}, including {courses}.",
        "成绩最好的是获得{grade}的{count}，其中包括{courses}。",
    ),
    "성적이 가장 낮은 과목은 {grade}를 받은 {count}이고, 그 가운데 몇 개는 {courses}입니다.": (
        "Your lowest grade is {grade}, in {count}, including {courses}.",
        "成绩最低的是获得{grade}的{count}，其中包括{courses}。",
    ),
    "평점평균이 가장 높은 학기는 {term}, {gpa}입니다.": (
        "Your highest semester GPA was {gpa}, in {term}.",
        "平均绩点最高的学期是{term}，为{gpa}。",
    ),
    "평점평균이 가장 낮은 학기는 {term}, {gpa}입니다.": (
        "Your lowest semester GPA was {gpa}, in {term}.",
        "平均绩点最低的学期是{term}，为{gpa}。",
    ),
    "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 높습니다.": (
        "Your latest semester GPA is {gpa}, {gap} higher than the semester before.",
        "最近一学期的平均绩点为{gpa}，比前一学期高{gap}。",
    ),
    "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 낮습니다.": (
        "Your latest semester GPA is {gpa}, {gap} lower than the semester before.",
        "最近一学期的平均绩点为{gpa}，比前一学期低{gap}。",
    ),
    "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기와 같습니다.": (
        "Your latest semester GPA is {gpa}, the same as the semester before.",
        "最近一学期的平均绩点为{gpa}，与前一学期相同。",
    ),
    "가장 크게 떨어진 학기는 {term}입니다({before} → {after}).": (
        "The biggest drop was in {term} ({before} → {after}).",
        "下降最多的学期是{term}（{before} → {after}）。",
    ),
    "앞 학기보다 떨어진 학기는 없습니다.": (
        "No semester was lower than the one before.",
        "没有比前一学期下降的学期。",
    ),
    "전체 평점평균 {gpa}, 이미 {goal} 이상입니다.": (
        "Your overall GPA is {gpa}, already at or above {goal}.",
        "总平均绩点为{gpa}，已经达到{goal}以上。",
    ),
    "졸업까지 남은 {credits}을 모두 들었을 때로 계산했습니다.": (
        "This assumes you take all {credits} left to graduate.",
        "这是按修完毕业所剩{credits}计算的。",
    ),
    "졸업 학점은 다 채웠으므로 한 학기({credits})를 더 듣는다고 보고 계산했습니다.": (
        "You already have all the credits you need, so this assumes one more semester ({credits}).",
        "毕业学分已修满，因此按再读一个学期（{credits}）计算。",
    ),
    "지금 {gpa}에서 {goal}까지 올리기는 어렵습니다. 남은 과목에서 모두 A+를 받아도 {most}입니다.": (
        "Going from {gpa} to {goal} is out of reach. Even with an A+ in everything left, you would have {most}.",
        "从目前的{gpa}提高到{goal}难以实现。即使剩余课程全部拿A+，也只有{most}。",
    ),
    "지금 {gpa}에서 {goal}까지 올리려면 앞으로 듣는 과목에서 평균 {need} 이상을 받아야 합니다.": (
        "To go from {gpa} to {goal}, you need an average of {need} or higher in the courses ahead.",
        "要从目前的{gpa}提高到{goal}，今后课程的平均绩点需达到{need}以上。",
    ),
    "{course}: {when}에 들었습니다.": (
        "{course}: you took it in {when}.",
        "{course}：在{when}修读。",
    ),
    "{course} 성적을 빼고 계산하면 전체 평점평균은 {after}입니다(지금은 {gpa}).": (
        "Without {course}, your overall GPA would be {after} (now {gpa}).",
        "不计{course}的成绩，总平均绩点为{after}（目前为{gpa}）。",
    ),
    "F로 남은 과목은 없습니다.": (
        "No course is left with an F.",
        "没有仍为F的课程。",
    ),
    "F로 남은 과목은 {courses}이고, 모두 {credits}입니다.": (
        "Courses left with an F: {courses} ({credits} in total).",
        "仍为F的课程：{courses}，共{credits}。",
    ),
    "재수강할 수 있는 과목(C+ 이하)은 없습니다.": (
        "You have no course you can retake (C+ or lower).",
        "没有可以重修的课程（C+及以下）。",
    ),
    "재수강한 과목은 없습니다.": ("You have not retaken any course.", "没有重修过的课程。"),
    "재수강한 과목은 {count}입니다: {courses}.": ("You have retaken {count}: {courses}.", "重修过的课程有{count}：{courses}。"),
    "재수강할 수 있는 과목은 {count}입니다.": (
        "You can retake {count}.",
        "可以重修的课程有{count}。",
    ),
    "평점을 가장 많이 올릴 수 있는 과목: {courses}.": (
        "Retaking these would raise your GPA the most: {courses}.",
        "最能提高绩点的课程：{courses}。",
    ),
    "한 과목을 다시 들어 {grade}를 받으면 전체 평점평균이 {gpa}에서 {after}까지 오릅니다.": (
        "An {grade} in one of them would take your overall GPA from {gpa} to {after}.",
        "重修其中一门并获得{grade}，总平均绩点可从{gpa}升至{after}。",
    ),
    "한 번 더 받으면 제적됩니다.": (
        "One more warning means dismissal.",
        "再受一次警告将被除籍。",
    ),
    "한 번 더 받아도 바로 제적되지는 않습니다.": (
        "One more warning would not dismiss you right away.",
        "再受一次警告也不会立即被除籍。",
    ),
    "학사경고가 통산 {limit}번이면 제적이고, 지금은 {count}번입니다.": (
        "Dismissal comes at {limit} warnings in total, and you have {count}.",
        "学业警告累计{limit}次将被除籍，目前为{count}次。",
    ),
    "이 기록에는 상담한 날짜가 없고 횟수만 있습니다.": (
        "This record shows only how many sessions you had, not the dates.",
        "本记录只有咨询次数，没有日期。",
    ),
    "물으신 과목을 컴퓨터공학전공 교육과정표에서 찾지 못했습니다. 지금까지 이수한 과목을 모두 적으니 여기서 확인하세요.": (
        "That course was not found in the Computer Engineering curriculum table. Here is every course you have completed, so you can check.",
        "在计算机工程专业课程表中没有找到您问的课程。以下列出已修完的全部课程，供您确认。",
    ),
    "다음 학기({term})에는 전공 과목부터 신청하세요. {label} {missing}이 남았습니다.": (
        "Next semester ({term}), register for major courses first. {label}: {missing} left.",
        "下学期（{term}）请先选专业课。{label}还差{missing}。",
    ),
    "졸업 학점은 다 채워서, 학점 때문에 다음 학기에 꼭 들어야 할 과목은 없습니다.": (
        "You have all the credits you need, so there is no course you must take next semester for credits.",
        "毕业学分已修满，下学期没有因学分而必须修的课程。",
    ),
    # --- 잘하는 분야와 과목 추천(course_advice.py) ---
    "{field}({gpa}, {count})": (
        "{field} ({gpa}, {count})",
        "{field}（{gpa}，{count}）",
    ),
    "평점평균 {gpa}. {courses}": (
        "GPA {gpa}. {courses}",
        "平均绩点{gpa}。{courses}",
    ),
    "다음 학기({term})에 들을 수 있는 과목": (
        "You can take next semester ({term})",
        "下学期（{term}）可以修的课程",
    ),
    "기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 그 과목부터 들으세요.": (
        "Your record does not show {course} as completed yet. Take that course first.",
        "您的记录中还没有修完{course}。请先修这门课。",
    ),
    "말씀하신 일에 맞춰 골라 둔 과목 목록은 아직 없습니다. 아래 과목은 그 일과 관계없이 성적만 보고 골랐습니다.": (
        "There is no course list for that kind of work here yet. The courses below were picked from your grades alone, not for that work.",
        "这里还没有针对您所说工作整理的课程清单。下面的课程只是根据您的成绩挑选的，与该工作无关。",
    ),
    "말씀하신 과목은 컴퓨터공학전공 과목 목록에서 찾지 못했습니다. 대신 성적을 보고 답합니다.": (
        "That course was not found in the Computer Engineering course list, so this answer goes by your grades instead.",
        "在计算机工学专业的课程目录里没有找到您说的课程，所以改为根据您的成绩来回答。",
    ),
    "기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 이 과목은 {before} 과목을 먼저 이수해야 들을 수 있으니 {before} 과목부터 들으세요.": (
        "Your record does not show {course} as completed yet. It requires {before} first, so start with {before}.",
        "您的记录中还没有修完{course}。这门课需要先修{before}，所以请先修{before}。",
    ),
    "기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 이 과목은 다음 학기({term})에 열리지 않습니다.": (
        "Your record does not show {course} as completed yet. It is not offered next semester ({term}).",
        "您的记录中还没有修完{course}。下学期（{term}）不开设这门课。",
    ),
    "{course} 과목을 먼저 이수해야 들을 수 있는 {next} 과목도 이미 이수했습니다.": (
        "You have also completed {next}, which requires {course} first.",
        "修完{course}之后才能修的{next}，您也已经修完了。",
    ),
    "{next} 과목은 {course} 과목을 먼저 이수해야 하는데, 그 조건은 이미 채웠습니다.": (
        "{next} requires {course} first, and you have already met that.",
        "{next}需要先修{course}，这个条件您已经满足。",
    ),
    "설계·실습이 든 과목 가운데 이어서 들을 것입니다.": (
        "Courses with design or lab work to take next:",
        "含设计、实践的课程中，接下来可以修的：",
    ),
    "이론만 있는 과목 가운데 이어서 들을 것입니다.": (
        "Lecture-only courses to take next:",
        "纯理论课程中，接下来可以修的：",
    ),
    "그 뒤에 들을 과목(괄호는 편성표의 학년과 학기)": (
        "Later (year and semester in the course plan)",
        "之后可以修的课程（括号内为课程表上的年级和学期）",
    ),
    "{course}({before}부터)": (
        "{course} (after {before})",
        "{course}（先修{before}）",
    ),
    "먼저 들을 과목이 있는 것": (
        "Needs another course first",
        "需要先修其他课程",
    ),
    "교육과정 책자({page}쪽)는 {career} 진로를 {track}에 적어 두었습니다.": (
        "The curriculum booklet (p. {page}) lists {career} as a career of the {track} advanced major.",
        "课程手册（第{page}页）把{career}列为{track}的就业方向。",
    ),
    "{fields} 분야는 빼고 견주었습니다.": (
        "This comparison leaves out {fields}.",
        "比较时未包括{fields}方面。",
    ),
    "{fields} 분야에서 이어서 들을 과목입니다.": (
        "Courses to take next in {fields}:",
        "{fields}方面接下来可以修的课程：",
    ),
    "분야는 학교가 정한 것이 아니라 아이오가 과목 이름과 책자의 해설을 보고 나누었습니다.": (
        "These areas are not official categories of the university. AIO grouped the courses by their names and booklet descriptions.",
        "这些方面不是学校规定的分类，而是AIO根据课程名称和手册说明划分的。",
    ),
    "{goal}에 도움이 되는 {count}과목 가운데 {taken}과목을 이수했습니다.": (
        "{goal}: you have completed {taken} of the {count} helpful courses.",
        "对{goal}有帮助的{count}门课中，您已修完{taken}门。",
    ),
    "{goal}에 도움이 되는 과목은 {count}개이고, 아직 이수한 과목은 없습니다.": (
        "{goal}: there are {count} helpful courses, and you have not completed any of them yet.",
        "对{goal}有帮助的课程有{count}门，您还没有修完其中任何一门。",
    ),
    "이어서 들을 과목입니다.": (
        "Courses to take next:",
        "接下来可以修的课程：",
    ),
    "여기서 더 들을 과목은 없습니다.": (
        "There is no further course to take here.",
        "这方面没有其他可修的课程。",
    ),
    "이수한 과목: {courses}.": (
        "Completed: {courses}.",
        "已修完：{courses}。",
    ),
    "과목은 아이오가 책자의 교과목 해설을 보고 골랐습니다.": (
        "AIO picked these courses from the booklet's course descriptions.",
        "这些课程是AIO根据手册的课程说明挑选的。",
    ),
    "{next} 과목은 {course} 과목을 먼저 이수해야 들을 수 있습니다.": (
        "You can take {next} only after completing {course}.",
        "修完{course}之后才能修{next}。",
    ),
    "{course} 과목을 먼저 이수해야 들을 수 있는 과목은 책자에 없습니다.": (
        "The booklet names no course that requires {course} first.",
        "手册中没有以{course}为先修课的课程。",
    ),
    "이론 과목과 설계·실습 과목을 견줄 만큼 들은 전공 과목이 아직 적습니다.": (
        "You have not taken enough major courses yet to compare lecture courses with design and lab courses.",
        "您修过的专业课还太少，无法比较理论课与设计、实践课。",
    ),
    "설계·실습이 든 과목과 이론만 있는 과목의 평점평균이 {gpa}로 같습니다.": (
        "Your GPA is the same, {gpa}, in courses with design or lab work and in lecture-only courses.",
        "含设计、实践的课程与纯理论课程的平均绩点相同，都是{gpa}。",
    ),
    "설계·실습이 든 과목의 평점평균이 더 높습니다({practice}). 이론만 있는 과목은 {lecture}입니다.": (
        "Your GPA is higher in courses with design or lab work ({practice}). In lecture-only courses it is {lecture}.",
        "含设计、实践的课程平均绩点更高（{practice}），纯理论课程为{lecture}。",
    ),
    "이론만 있는 과목의 평점평균이 더 높습니다({lecture}). 설계·실습이 든 과목은 {practice}입니다.": (
        "Your GPA is higher in lecture-only courses ({lecture}). In courses with design or lab work it is {practice}.",
        "纯理论课程的平均绩点更高（{lecture}），含设计、实践的课程为{practice}。",
    ),
    "설계·실습이 든 과목": (
        "With design or lab work",
        "含设计、实践的课程",
    ),
    "이론만 있는 과목": (
        "Lecture only",
        "纯理论课程",
    ),
    "이론과 설계·실습은 책자(406쪽)의 과목별 시간표로 나누었습니다. 전공 과목만 견주고 수학과 교양은 세지 않았습니다. 이름이 바뀐 전공 과목은 지금의 과목으로 보고, 시간표가 없는 과목은 뺐습니다.": (
        "Lecture and design or lab hours come from the course timetable in the booklet (p. 406). Only major courses are compared; math and general education are not counted. Renamed major courses are counted as their current course, and courses without a timetable are left out.",
        "理论与设计、实践的区分依据手册（第406页）中各课程的学时。只比较专业课，数学和通识课不计入。更名的专业课按现在的课程计算，没有学时表的课程也不计入。",
    ),
    "잘하는 분야를 가릴 만큼 들은 과목이 아직 적습니다. 한 분야에서 두 과목은 들어야 견줍니다.": (
        "You have not taken enough courses yet to tell your strongest area. At least two courses in an area are needed.",
        "您修过的课程还太少，无法判断擅长的方面。每个方面至少要修过两门才能比较。",
    ),
    "{field} 분야에서 들은 과목은 {course} 하나이고, 성적은 {grade}입니다.": (
        "You have taken one course in {field}: {course}, with the grade {grade}.",
        "{field}方面您只修过{course}一门课，成绩为{grade}。",
    ),
    "{fields} 분야에서 재수강할 수 있는 과목(C+ 이하): {courses}.": (
        "Courses in {fields} that you can retake (C+ or lower): {courses}.",
        "{fields}方面可以重修的课程（C+及以下）：{courses}。",
    ),
    "편성 학기가 지났는데 아직 이수하지 않은 전공필수: {courses}.": (
        "Required major courses whose scheduled term has passed and that you have not completed: {courses}.",
        "开课学期已过但尚未修完的专业必修课：{courses}。",
    ),
    "아직 더 들을 과목이 있습니다.": (
        "There are still courses to take.",
        "还有课程需要修。",
    ),
    "{fields} 분야에서 더 들을 과목은 없습니다.": (
        "No courses are left to take in {fields}.",
        "{fields}方面没有剩余课程可修了。",
    ),
    "아직 견주기 어렵습니다. 한 분야에서 두 과목은 들어야 평점을 견줍니다.": (
        "It is too early to compare. Averages are compared only when you have taken at least two courses in each area.",
        "现在还难以比较。每个方面至少修过两门课才会比较平均绩点。",
    ),
    "전체 평점평균 {gpa}보다 높습니다.": (
        "That is higher than your overall GPA of {gpa}.",
        "高于您的总平均绩点{gpa}。",
    ),
    "전체 평점평균 {gpa}보다 낮습니다.": (
        "That is lower than your overall GPA of {gpa}.",
        "低于您的总平均绩点{gpa}。",
    ),
    "전체 평점평균과 같습니다.": (
        "That equals your overall GPA.",
        "与您的总平均绩点相同。",
    ),
    "이 기록에서 확인된 남은 요건: {list}.": (
        "Requirements this record shows as still open: {list}.",
        "此记录中确认尚未满足的要求：{list}。",
    ),
    "1학년 과목이라 권하지 않은 것: {courses}.": (
        "Not suggested because they are first-year courses: {courses}.",
        "因属于一年级课程而未推荐：{courses}。",
    ),
    "가장 먼저 다시 들을 과목은 F를 받은 전공필수 {courses}입니다.": (
        "Retake this required major course first, because you got an F: {courses}.",
        "最先要重修的是得了F的专业必修课：{courses}。",
    ),
    "그다음은 다음 학기에 열리는 전공필수 {courses}입니다.": (
        "After that come the required major courses open next semester: {courses}.",
        "其次是下学期开设的专业必修课：{courses}。",
    ),
    "아직 듣지 않은 과목 가운데 2026학년도 편성표에 전공필수로 표시된 것은 {courses}입니다.": (
        "Courses you have not taken that the 2026 course table marks as required major courses: {courses}.",
        "您尚未修读、且在2026学年课程表中标为专业必修的课程：{courses}。",
    ),
    "{year}학년도 입학생에게도 모두 필수인지는 학과에 확인하세요.": (
        "Ask your department whether all of them are required for {year} entrants too.",
        "这些课程对{year}学年入学的学生是否也都是必修，请向所在系确认。",
    ),
    "{course} 과목은 C+ 이하라서 다음 학기({term})에 재수강할 수도 있습니다.": (
        "{course} is C+ or lower, so you can also retake it next semester ({term}).",
        "{course}的成绩在C+及以下，所以下学期（{term}）也可以重修。",
    ),
    "{course} 과목은 C+ 이하라서 재수강할 수도 있습니다. 다음 학기({term})에는 열리지 않습니다.": (
        "{course} is C+ or lower, so you can also retake it. It is not offered next semester ({term}).",
        "{course}的成绩在C+及以下，所以也可以重修。下学期（{term}）不开设这门课。",
    ),
    "C+ 이하인 과목은 재수강할 수 있습니다.": (
        "Courses graded C+ or lower can be retaken.",
        "成绩在C+及以下的课程可以重修。",
    ),
    "{fields} 분야에서 들은 과목은 아직 없습니다.": (
        "You have not taken any course in {fields} yet.",
        "您还没有修过{fields}方面的课程。",
    ),
    "평점이 더 높은 분야는 {field}입니다.": (
        "Your GPA is higher in {field}.",
        "绩点更高的方面是{field}。",
    ),
    "{fields} 분야의 평점이 같습니다.": (
        "Your GPA is the same in {fields}.",
        "{fields}的绩点相同。",
    ),
    "성적이 가장 좋은 분야는 {fields}입니다.": (
        "Your best grades are in {fields}.",
        "成绩最好的方面是{fields}。",
    ),
    "가장 낮은 분야는 {fields}입니다.": (
        "Your lowest grades are in {fields}.",
        "成绩最低的方面是{fields}。",
    ),
    "성적이 좋은 분야부터 차례로 보아, 들을 과목이 남은 분야를 골랐습니다.": (
        "Going down from your best area, these are the areas that still have courses for you.",
        "从成绩好的方面依次查看，选出了还有课可修的方面。",
    ),
    "책자({page}쪽)의 진로와 이어지는 분야 가운데 성적이 가장 좋은 것은 {fields}입니다. 가까운 진로: {careers}. 성적만 보고 고른 것이니 참고만 하세요.": (
        "Among the areas linked to careers in the booklet (p. {page}), your best grades are in {fields}. Related careers: {careers}. This looks only at your grades, so take it as a hint.",
        "在与手册（第{page}页）所列就业方向相关的方面中，您成绩最好的是{fields}。相近的就业方向：{careers}。这只是根据成绩挑选的，仅供参考。",
    ),
    "{field} 분야의 평점평균은 {gpa}입니다.": (
        "Your GPA in {field} is {gpa}.",
        "{field}方面的平均绩点是{gpa}。",
    ),
    "없음": (
        "none",
        "无",
    ),
    "{courses} 외 {count}과목": (
        "{courses} and {count} more",
        "{courses}，另有{count}门",
    ),
    "편성표에서 다음 학기({term})에 열리는 것: {courses}.": (
        "Open next semester ({term}) in the course table: {courses}.",
        "课程表中下学期（{term}）开设的：{courses}。",
    ),
    "편성표에서 다음 학기({term})에 열리는 것은 없습니다.": (
        "Nothing here opens next semester ({term}).",
        "其中没有下学期（{term}）开设的课程。",
    ),
    "평점평균 {gpa}점은 졸업 기준 {required}점보다 낮습니다. 새 과목보다 재수강을 먼저 생각해 보세요.": (
        "Your GPA of {gpa} is below the {required} needed to graduate. Consider retaking courses before adding new ones.",
        "您的平均绩点{gpa}低于毕业要求的{required}。建议先考虑重修，再选新课。",
    ),
    "졸업에 필요한 총학점 {credits}학점은 이미 채웠습니다. 과목은 더 듣고 싶을 때 참고하세요.": (
        "You already have the {credits} total credits needed to graduate. These courses are only for if you want to take more.",
        "毕业所需的总学分{credits}学分已经修满。这些课程供您想继续修课时参考。",
    ),
    "한 과목만 들은 분야는 견주지 않았습니다: {fields}.": (
        "Areas where you have taken only one course were not compared: {fields}.",
        "只修过一门课的方面未作比较：{fields}。",
    ),
    "차이({gap})는 아주 작습니다.": (
        "The difference ({gap}) is very small.",
        "差距（{gap}）很小。",
    ),
    "아직 이수하지 않은 필수 교양: {courses}.": (
        "Required general courses you have not completed: {courses}.",
        "尚未修完的必修通识课：{courses}。",
    ),
    "{course} 성적은 F라서 이수한 것으로 세지 않습니다. 다음 학기({term})에 열리니 그 과목부터 다시 들으세요.": (
        "Your grade in {course} is F, so it does not count as completed. It is offered next semester ({term}), so retake it first.",
        "您{course}的成绩是F，不算修完。下学期（{term}）会开设，请先重修这门课。",
    ),
    "{course} 성적은 F라서 이수한 것으로 세지 않습니다. 다시 들어야 하는데, 다음 학기({term})에는 열리지 않습니다.": (
        "Your grade in {course} is F, so it does not count as completed. You need to retake it, but it is not offered next semester ({term}).",
        "您{course}的成绩是F，不算修完。需要重修，但下学期（{term}）不开设。",
    ),
    "한 번에 {count}과목까지만 봅니다. 따로 물어보세요: {courses}.": (
        "I can look at up to {count} courses at a time. Please ask about these separately: {courses}.",
        "一次最多查看{count}门课。请另外询问：{courses}。",
    ),
    "전공필수가 먼저입니다.": (
        "Required major courses come first.",
        "专业必修课优先。",
    ),
    "{course} 성적은 {grade}입니다.": (
        "Your grade in {course} is {grade}.",
        "{course}的成绩是{grade}。",
    ),
    # --- 판정하지 않은 요건 ---
    "2023학년도 입학자의 전공필수 전체 목록을 확인하지 못해 판정하지 않았습니다. 학과에 확인하세요.": (
        "Not checked, because the full list of required major courses for 2023 entrants has not been confirmed. Ask your department.",
        "因尚未确认2023学年入学者的专业必修完整清单，未作判定。请向院系确认。",
    ),
    "학사운영 규정 제195조에 있지만 2023학년도 입학자에게 적용되는지 확인하지 못했습니다. 학과에 확인하세요.": (
        "It is listed in Article 195 of the Academic Affairs Regulations, but whether it applies to 2023 entrants has not been confirmed. "
        "Ask your department.",
        "学务运营规定第195条列有此项，但尚未确认是否适用于2023学年入学者。请向院系确认。",
    ),
    "이 기록에 결과가 없습니다. 학과에 확인하세요.": ("This record has no result for it. Ask your department.", "本记录中没有相关结果。请向院系确认。"),
})


def say(template: str, lang: Lang, **slots: object) -> str:
    """문장 하나를 화면 언어로 고른 뒤 자리를 채운다."""
    return SENTENCES(template, lang).format(**slots)


def listed(items: Iterable[str], lang: Lang) -> str:
    """여러 개를 한 줄로 잇는다. 중국어는 모점(、)을 쓴다."""
    return ("、" if lang == "zh" else ", ").join(items)


def sentences(parts: Iterable[str | None], lang: Lang) -> str:
    """문장을 잇는다. 없는 문장(None)은 빼고, 중국어는 띄우지 않는다."""
    return ("" if lang == "zh" else " ").join(part for part in parts if part)
