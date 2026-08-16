import streamlit as st
import sqlite3
import pandas as pd
from streamlit_calendar import calendar

# ==========================================
# 1. 초기 설정 및 DB 헬퍼 함수
# ==========================================
st.set_page_config(page_title="동학년 일정/예약 대시보드", page_icon="🏫", layout="wide")

DB_FILE = "school_collab_v4.db"

def get_db_connection():
    """안전한 DB 연결 반환 (Row factory 적용)"""
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """테이블 스키마 초기화 및 데이터 마이그레이션"""
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS Settings (key TEXT PRIMARY KEY, value TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS ScheduleChanges (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            date TEXT, 
            period INTEGER, 
            from_class TEXT, 
            to_class TEXT, 
            subject TEXT, 
            status TEXT
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS Resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT UNIQUE
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS Reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            resource_id INTEGER, 
            date TEXT, 
            period INTEGER, 
            teacher TEXT
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS Notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            date TEXT, 
            target_class TEXT, 
            content TEXT
        )''')
        
        # 기존 데이터 상태 호환 처리 ('요청됨(대기)' -> '신청 중', '확정됨' -> '완료')
        c.execute("UPDATE ScheduleChanges SET status='신청 중' WHERE status LIKE '%요청%' OR status LIKE '%대기%'")
        c.execute("UPDATE ScheduleChanges SET status='완료' WHERE status LIKE '%확정%'")
        
        c.execute("INSERT OR IGNORE INTO Settings (key, value) VALUES ('num_classes', '4')")
        conn.commit()

init_db()

# 초등학교 표준 교시별 시간 매핑 (달력 표시용)
time_map = {
    1: {"start": "09:00:00", "end": "09:40:00"},
    2: {"start": "09:50:00", "end": "10:30:00"},
    3: {"start": "10:40:00", "end": "11:20:00"},
    4: {"start": "11:30:00", "end": "12:10:00"},
    5: {"start": "13:00:00", "end": "13:40:00"},
    6: {"start": "13:50:00", "end": "14:30:00"}
}

# ==========================================
# 2. 커스텀 CSS 스타일링
# ==========================================
st.markdown("""
<style>
    /* 1. 상단 메뉴 탭 글자 크기 대폭 확대 (+5pt 수준 확장) */
    button[data-baseweb="tab"] {
        font-size: 1.55rem !important;
        font-weight: 800 !important;
        padding: 12px 24px !important;
    }
    button[data-baseweb="tab"] div {
        font-size: 1.55rem !important;
    }
    
    /* 2. 주말 및 공휴일 배경색 지정 */
    /* 토요일: 연한 파란색 배경 */
    .fc-day-sat {
        background-color: #F0F7FF !important;
    }
    .fc-col-header-cell.fc-day-sat a {
        color: #1976D2 !important;
        font-weight: bold;
    }
    
    /* 일요일 및 휴일: 연한 빨간색 배경 */
    .fc-day-sun {
        background-color: #FFF2F2 !important;
    }
    .fc-col-header-cell.fc-day-sun a {
        color: #D32F2F !important;
        font-weight: bold;
    }

    /* 3. 달력 내 텍스트 줄바꿈 및 글자 중복 표기 방지 */
    .fc-event-main-frame {
        display: block !important;
    }
    .fc-event-time {
        display: none !important; /* 기본 시간 태그와 제목 간의 중복 텍스트 표시 충돌 방지 */
    }
    .fc-event-title {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        word-break: break-all !important;
        line-height: 1.3 !important;
        display: block !important;
        padding: 2px 4px !important;
    }
    .fc-daygrid-event {
        white-space: normal !important;
        height: auto !important;
        margin-bottom: 3px !important;
        border-radius: 4px !important;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 3. 사이드바 (기본 설정 및 자원 관리)
# ==========================================
with st.sidebar:
    st.title("⚙️ 대시보드 설정")
    
    # 학급 수 설정
    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT value FROM Settings WHERE key='num_classes'")
        setting_val = c.fetchone()
        num_classes = int(setting_val['value']) if setting_val else 4
    
    class_list = [f"{i}반" for i in range(1, num_classes + 1)]
    all_targets = ["학년공통"] + class_list
    
    st.subheader("1. 운영 학급수")
    new_classes = st.number_input("학급수 설정", value=num_classes, min_value=1, max_value=20, step=1)
    if st.button("학급수 저장", use_container_width=True):
        with get_db_connection() as conn:
            conn.execute("UPDATE Settings SET value=? WHERE key='num_classes'", (str(new_classes),))
            conn.commit()
        st.success("학급수가 저장되었습니다!")
        st.rerun()
        
    st.divider()
    
    # 공용 교구/장소 관리
    st.subheader("2. 공용 교구/장소 관리")
    new_res = st.text_input("새 자원 추가 (예: 강당, 태블릿)")
    if st.button("자원 추가", use_container_width=True):
        if new_res.strip():
            try:
                with get_db_connection() as conn:
                    conn.execute("INSERT INTO Resources (name) VALUES (?)", (new_res.strip(),))
                    conn.commit()
                st.success(f"'{new_res.strip()}' 추가 완료!")
                st.rerun()
            except sqlite3.IntegrityError:
                st.error("이미 등록된 교구/장소 이름입니다.")
        else:
            st.warning("자원 이름을 입력해주세요.")
            
    st.caption("📋 등록된 자원 목록")
    with get_db_connection() as conn:
        resources = conn.execute("SELECT id, name FROM Resources ORDER BY name ASC").fetchall()
    
    if resources:
        for res in resources:
            r_col1, r_col2 = st.columns([3, 1])
            r_col1.write(f"• {res['name']}")
            if r_col2.button("삭제", key=f"del_res_{res['id']}"):
                with get_db_connection() as conn:
                    conn.execute("DELETE FROM Resources WHERE id=?", (res['id'],))
                    conn.execute("DELETE FROM Reservations WHERE resource_id=?", (res['id'],))
                    conn.commit()
                st.rerun()
    else:
        st.info("등록된 공용 자원이 없습니다.")

# ==========================================
# 4. 상단 메뉴 (기능 탭)
# ==========================================
st.title("🏫 동학년 일정/예약 대시보드")

tab1, tab2, tab3 = st.tabs(["🔄 시간표 교환 관리", "📦 교구 및 장소 예약", "📝 기타 (학급/학년 메모)"])

# ------------------------------------------
# 탭 1: 시간표 교환 관리
# ------------------------------------------
with tab1:
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.markdown("#### ➕ 새 시간표 교환 신청")
        with st.form("schedule_form"):
            s_date = st.date_input("변경 날짜")
            s_period = st.selectbox("교시", [1, 2, 3, 4, 5, 6])
            s_from = st.selectbox("요청 학급 (내 학급)", class_list)
            s_to = st.selectbox("대상 학급 (바꿀 학급)", class_list)
            s_subject = st.text_input("대상 교과 (예: 체육)")
            
            if st.form_submit_button("신청하기", use_container_width=True):
                if s_from == s_to:
                    st.error("요청 학급과 대상 학급이 같습니다.")
                elif not s_subject.strip():
                    st.error("교과를 입력해주세요.")
                else:
                    with get_db_connection() as conn:
                        conn.execute(
                            "INSERT INTO ScheduleChanges (date, period, from_class, to_class, subject, status) VALUES (?,?,?,?,?,?)",
                            (str(s_date), s_period, s_from, s_to, s_subject.strip(), '신청 중')
                        )
                        conn.commit()
                    st.success("시간표 교환 신청이 등록되었습니다!")
                    st.rerun()
                    
    with col2:
        st.markdown("#### 📋 교환 신청 및 수락 현황")
        with get_db_connection() as conn:
            all_changes = conn.execute("SELECT id, date, period, from_class, to_class, subject, status FROM ScheduleChanges ORDER BY date DESC, period ASC").fetchall()
        
        if all_changes:
            for chg in all_changes:
                chg_id, d, p, f_cls, t_cls, sub, status = (
                    chg["id"], chg["date"], chg["period"], chg["from_class"], chg["to_class"], chg["subject"], chg["status"]
                )
                
                with st.container(border=True):
                    st.markdown(f"**{d} ({p}교시)** | `{f_cls}` ➡️ `{t_cls}` (교과: {sub})")
                    
                    if status == '신청 중':
                        cols = st.columns([5, 2.5, 2.5])
                        cols[0].warning("상태: 신청 중 ⏳")
                        if cols[1].button("수락 ✅", key=f"accept_{chg_id}", use_container_width=True):
                            with get_db_connection() as conn:
                                conn.execute("UPDATE ScheduleChanges SET status='완료' WHERE id=?", (chg_id,))
                                conn.commit()
                            st.rerun()
                        if cols[2].button("거절/취소 ❌", key=f"reject_{chg_id}", use_container_width=True):
                            with get_db_connection() as conn:
                                conn.execute("DELETE FROM ScheduleChanges WHERE id=?", (chg_id,))
                                conn.commit()
                            st.rerun()
                    else:
                        r_cols = st.columns([8, 2])
                        r_cols[0].success("상태: 완료 ✅")
                        if r_cols[1].button("삭제 🗑️", key=f"del_sch_{chg_id}", use_container_width=True):
                            with get_db_connection() as conn:
                                conn.execute("DELETE FROM ScheduleChanges WHERE id=?", (chg_id,))
                                conn.commit()
                            st.rerun()
        else:
            st.info("등록된 시간표 교환 내역이 없습니다.")

    st.markdown("---")
    with get_db_connection() as conn:
        df_sch = pd.read_sql_query("SELECT date as 날짜, period as 교시, from_class as 요청학급, to_class as 대상학급, subject as 교과, status as 상태 FROM ScheduleChanges ORDER BY date DESC", conn)
    if not df_sch.empty:
        st.download_button(
            label="📥 시간표 교환 전체 내역 다운로드 (CSV)",
            data=df_sch.to_csv(index=False).encode('utf-8-sig'),
            file_name="시간표_교환_내역.csv",
            mime="text/csv"
        )

# ------------------------------------------
# 탭 2: 교구 및 장소 예약
# ------------------------------------------
with tab2:
    with get_db_connection() as conn:
        resources = conn.execute("SELECT id, name FROM Resources ORDER BY name ASC").fetchall()
    
    if resources:
        res_dict = {res["name"]: res["id"] for res in resources}
        col1, col2 = st.columns([1, 1])
        
        with col1:
            st.markdown("#### ➕ 교구/장소 예약하기")
            with st.form("reserve_form"):
                r_res = st.selectbox("교구/장소 선택", list(res_dict.keys()))
                r_date = st.date_input("사용 날짜", key="res_date_input")
                r_period = st.selectbox("사용 교시", [1, 2, 3, 4, 5, 6])
                r_teacher = st.selectbox("예약 학급", class_list)
                
                if st.form_submit_button("예약 확정하기", use_container_width=True):
                    res_id = res_dict[r_res]
                    with get_db_connection() as conn:
                        cur = conn.cursor()
                        cur.execute(
                            "SELECT COUNT(*) FROM Reservations WHERE resource_id=? AND date=? AND period=?", 
                            (res_id, str(r_date), r_period)
                        )
                        if cur.fetchone()[0] > 0:
                            st.error("⚠️ 해당 시간에 이미 예약이 있습니다. 상단의 달력을 확인하시고 다른 교시를 선택하세요.")
                        else:
                            cur.execute(
                                "INSERT INTO Reservations (resource_id, date, period, teacher) VALUES (?,?,?,?)", 
                                (res_id, str(r_date), r_period, r_teacher)
                            )
                            conn.commit()
                            st.success("예약 완료!")
                            st.rerun()
        
        with col2:
            st.markdown("#### 📋 최근 예약 목록")
            with get_db_connection() as conn:
                res_rows = conn.execute("""
                    SELECT r.id, r.date, r.period, res.name as res_name, r.teacher 
                    FROM Reservations r 
                    JOIN Resources res ON r.resource_id = res.id 
                    ORDER BY r.date DESC, r.period ASC LIMIT 10
                """).fetchall()
                
            if res_rows:
                for row in res_rows:
                    r_id, r_dt, r_p, r_nm, r_tc = row["id"], row["date"], row["period"], row["res_name"], row["teacher"]
                    with st.container(border=True):
                        rc1, rc2 = st.columns([8, 2])
                        rc1.markdown(f"**{r_dt} ({r_p}교시)** | **{r_nm}** (`{r_tc}`)")
                        if rc2.button("취소 🗑️", key=f"del_resv_{r_id}", use_container_width=True):
                            with get_db_connection() as conn:
                                conn.execute("DELETE FROM Reservations WHERE id=?", (r_id,))
                                conn.commit()
                            st.rerun()
            else:
                st.info("예약 내역이 없습니다.")

        st.markdown("---")
        with get_db_connection() as conn:
            df_res = pd.read_sql_query("""
                SELECT r.date as 날짜, r.period || '교시' as 교시, res.name as 교구명, r.teacher as 예약학급 
                FROM Reservations r JOIN Resources res ON r.resource_id = res.id 
                ORDER BY r.date DESC, r.period ASC
            """, conn)
        if not df_res.empty:
            st.download_button(
                label="📥 교구 예약 전체 내역 다운로드 (CSV)",
                data=df_res.to_csv(index=False).encode('utf-8-sig'),
                file_name="교구_예약_내역.csv",
                mime="text/csv"
            )
    else:
        st.warning("👈 왼쪽 사이드바에서 먼저 교구나 장소를 등록해주세요.")

# ------------------------------------------
# 탭 3: 기타 (학급/학년 메모)
# ------------------------------------------
with tab3:
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.markdown("#### ➕ 간단한 일정/메모 등록")
        with st.form("note_form"):
            n_date = st.date_input("일정 날짜", key="note_date_input")
            n_target = st.selectbox("대상 구분", all_targets)
            n_content = st.text_input("메모 내용 (예: 학년 협의회, 공개수업, 현장체험학습 등)")
            
            if st.form_submit_button("메모 저장하기", use_container_width=True):
                if not n_content.strip():
                    st.error("메모 내용을 입력해주세요.")
                else:
                    with get_db_connection() as conn:
                        conn.execute(
                            "INSERT INTO Notes (date, target_class, content) VALUES (?,?,?)",
                            (str(n_date), n_target, n_content.strip())
                        )
                        conn.commit()
                    st.success("메모가 등록되었습니다!")
                    st.rerun()
                    
    with col2:
        st.markdown("#### 📋 등록된 메모 목록")
        with get_db_connection() as conn:
            notes_rows = conn.execute("SELECT id, date, target_class, content FROM Notes ORDER BY date DESC LIMIT 15").fetchall()
        
        if notes_rows:
            for row in notes_rows:
                n_id, n_dt, n_tgt, n_cnt = row["id"], row["date"], row["target_class"], row["content"]
                with st.container(border=True):
                    nc1, nc2 = st.columns([8, 2])
                    nc1.markdown(f"**{n_dt}** | `[{n_tgt}]` {n_cnt}")
                    if nc2.button("삭제 🗑️", key=f"del_note_{n_id}", use_container_width=True):
                        with get_db_connection() as conn:
                            conn.execute("DELETE FROM Notes WHERE id=?", (n_id,))
                            conn.commit()
                        st.rerun()
        else:
            st.info("등록된 메모가 없습니다.")
            
    st.markdown("---")
    with get_db_connection() as conn:
        df_notes = pd.read_sql_query("SELECT date as 날짜, target_class as 대상, content as 내용 FROM Notes ORDER BY date DESC", conn)
    if not df_notes.empty:
        st.download_button(
            label="📥 메모 전체 내역 다운로드 (CSV)",
            data=df_notes.to_csv(index=False).encode('utf-8-sig'),
            file_name="학급_학년_메모.csv",
            mime="text/csv"
        )

st.divider()

# ==========================================
# 5. 하단: 통합 캘린더
# ==========================================
st.markdown("### 📅 통합 일정 캘린더")

# 학급 필터 UI
filter_col1, filter_col2 = st.columns([2, 8])
with filter_col1:
    selected_filter = st.selectbox("🔍 캘린더 학급 필터", ["전체 보기"] + class_list)

events = []

# DB 데이터 조회 및 캘린더 이벤트 매핑
with get_db_connection() as conn:
    # 1) 시간표 교환 내역
    schedules = conn.execute("SELECT id, date, period, from_class, to_class, subject, status FROM ScheduleChanges").fetchall()
    for row in schedules:
        chg_id, dt, p, f_cls, t_cls, sub, status = (
            row["id"], row["date"], row["period"], row["from_class"], row["to_class"], row["subject"], row["status"]
        )
        if selected_filter != "전체 보기" and (selected_filter not in [f_cls, t_cls]):
            continue
            
        color = "#2E7D32" if status == '완료' else "#E65100"  # 완료: 짙은 초록, 신청 중: 짙은 주황
        title = f"[{p}교시 시간표] {f_cls}↔{t_cls} ({sub}) - {status}"
        
        events.append({
            "title": title,
            "start": f"{dt}T{time_map[p]['start']}",
            "end": f"{dt}T{time_map[p]['end']}",
            "color": color
        })

    # 2) 교구/장소 예약 내역
    reservations = conn.execute("""
        SELECT r.id, r.date, r.period, r.teacher, res.name as res_name 
        FROM Reservations r 
        JOIN Resources res ON r.resource_id = res.id
    """).fetchall()
    for row in reservations:
        dt, p, teacher, res_name = row["date"], row["period"], row["teacher"], row["res_name"]
        if selected_filter != "전체 보기" and selected_filter != teacher:
            continue
            
        title = f"[{p}교시 예약] {res_name} ({teacher})"
        events.append({
            "title": title,
            "start": f"{dt}T{time_map[p]['start']}",
            "end": f"{dt}T{time_map[p]['end']}",
            "color": "#1565C0"  # 예약: 짙은 파랑
        })

    # 3) 기타 메모 내역
    notes = conn.execute("SELECT id, date, target_class, content FROM Notes").fetchall()
    for row in notes:
        dt, tgt, cnt = row["date"], row["target_class"], row["content"]
        if selected_filter != "전체 보기" and tgt not in ["학년공통", selected_filter]:
            continue
            
        title = f"📌 [{tgt}] {cnt}"
        events.append({
            "title": title,
            "start": dt,
            "allDay": True,
            "color": "#6A1B9A"  # 메모: 보라색
        })

# 캘린더 렌더링 옵션
cal_options = {
    "headerToolbar": {
        "left": "today prev,next",
        "center": "title",
        "right": "dayGridMonth,timeGridWeek,listMonth",
    },
    "initialView": "dayGridMonth",
    "slotMinTime": "08:00:00",
    "slotMaxTime": "16:00:00",
    "locale": "ko"
}

calendar(events=events, options=cal_options, key="master_cal")