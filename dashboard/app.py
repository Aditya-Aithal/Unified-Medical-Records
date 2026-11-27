from io import BytesIO
import os
import time
from datetime import date

from PIL import Image, ImageDraw
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")


def _auth_headers() -> dict[str, str]:
    token = st.session_state.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _show_api_error(resp: requests.Response) -> None:
    try:
        body = resp.json()
        err = body.get("error", {})
        code = err.get("code", resp.status_code)
        message = err.get("message", resp.text)
        st.error(f"Error ({code}): {message}")
    except Exception:
        st.error(f"Request failed ({resp.status_code}): {resp.text}")


def _api_get(path: str, params: dict | None = None) -> dict | None:
    try:
        resp = requests.get(
            f"{API_BASE_URL}{path}",
            headers=_auth_headers(),
            params=params,
            timeout=15,
        )
    except requests.RequestException as exc:
        st.error(f"Backend connection error: {exc}")
        return None
    if not resp.ok:
        _show_api_error(resp)
        return None
    return resp.json()


def _api_post(path: str, json_body: dict | None = None, files=None) -> dict | None:
    try:
        resp = requests.post(
            f"{API_BASE_URL}{path}",
            headers=_auth_headers(),
            json=json_body,
            files=files,
            timeout=30,
        )
    except requests.RequestException as exc:
        st.error(f"Backend connection error: {exc}")
        return None
    if not resp.ok:
        _show_api_error(resp)
        return None
    return resp.json()


def _api_patch(path: str, json_body: dict) -> dict | None:
    try:
        resp = requests.patch(
            f"{API_BASE_URL}{path}",
            headers=_auth_headers(),
            json=json_body,
            timeout=15,
        )
    except requests.RequestException as exc:
        st.error(f"Backend connection error: {exc}")
        return None
    if not resp.ok:
        _show_api_error(resp)
        return None
    return resp.json()


def render_review_queue() -> None:
    st.header("Review Queue")
    data = _api_get("/review-queue")
    if not data:
        return
    items = data.get("items", [])
    st.caption(f"Items needing review: {data.get('total', len(items))}")
    if not items:
        st.info("No low-confidence unreviewed items.")
        return

    for item in items:
        item_id = item["item_id"]
        d = item["data"]
        with st.expander(
            f"[{item['item_type'].upper()}] confidence={item['confidence']:.2f} | id={item_id}",
            expanded=True,
        ):
            col_img, col_ctrl = st.columns([1, 1])

            with col_img:
                page = d.get("source_page", 1)
                try:
                    img_resp = requests.get(
                        f"{API_BASE_URL}/documents/{item['document_id']}/pages/{page}/image",
                        headers=_auth_headers(),
                        timeout=15,
                    )
                    if img_resp.ok:
                        img = Image.open(BytesIO(img_resp.content)).convert("RGB")
                        bbox = d.get("bbox")
                        if bbox and len(bbox) == 4:
                            w, h = img.size
                            draw = ImageDraw.Draw(img)
                            draw.rectangle(
                                [bbox[0] * w, bbox[1] * h, bbox[2] * w, bbox[3] * h],
                                outline="red",
                                width=3,
                            )
                        st.image(img, caption=f"Page {page}", use_container_width=True)
                    else:
                        _show_api_error(img_resp)
                except requests.RequestException as exc:
                    st.error(f"Image load error: {exc}")

            with col_ctrl:
                st.json(d)
                b1, b2 = st.columns(2)
                if b1.button("Confirm", key=f"confirm_{item_id}"):
                    if _api_patch(f"/items/{item_id}/review", {"action": "confirm"}):
                        st.success("Confirmed")
                        st.rerun()
                if b2.button("Reject", key=f"reject_{item_id}"):
                    if _api_patch(f"/items/{item_id}/review", {"action": "reject"}):
                        st.success("Rejected")
                        st.rerun()

                with st.form(f"edit_form_{item_id}"):
                    if item["item_type"] == "lab":
                        new_val = st.number_input("Value", value=float(d["value"]), key=f"val_{item_id}")
                        new_unit = st.text_input("Unit", value=d["unit"], key=f"unit_{item_id}")
                        edit_payload = {"value": new_val, "unit": new_unit}
                    elif item["item_type"] == "medication":
                        new_name = st.text_input("Name", value=d["name"], key=f"name_{item_id}")
                        new_dose = st.text_input("Dose", value=d.get("dose") or "", key=f"dose_{item_id}")
                        edit_payload = {"name": new_name, "dose": new_dose or None}
                    else:
                        new_text = st.text_input("Text", value=d["text"], key=f"text_{item_id}")
                        edit_payload = {"text": new_text}

                    if st.form_submit_button("Save Edit"):
                        if _api_patch(
                            f"/items/{item_id}/review",
                            {"action": "edit", "data": edit_payload},
                        ):
                            st.success("Edited")
                            st.rerun()


def render_login() -> None:
    st.title("Unified Medical Records")
    st.subheader("Sign In")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")

    if submitted:
        data = _api_post("/auth/login", json_body={"username": username, "password": password})
        if data:
            st.session_state["access_token"] = data["access_token"]
            st.session_state["role"] = data["role"]
            st.session_state["user_id"] = data["user_id"]
            st.session_state["patient_id"] = data.get("patient_id")
            st.session_state["selected_patient_id"] = data.get("patient_id")
            st.rerun()


def render_patient_list() -> None:
    st.header("Patients")
    search_q = st.text_input("Search by name", value="")
    params = {"q": search_q} if search_q.strip() else None
    data = _api_get("/patients", params=params)

    if data:
        items = data.get("items", [])
        st.caption(f"Total patients: {data.get('total', len(items))}")
        for patient in items:
            cols = st.columns([3, 2, 1, 1])
            cols[0].write(f"**{patient['full_name']}**")
            cols[1].write(f"DOB: {patient['date_of_birth']}")
            cols[2].write(patient["sex"])
            if cols[3].button("Open", key=f"open_{patient['patient_id']}"):
                st.session_state["selected_patient_id"] = patient["patient_id"]
                st.rerun()

    st.divider()
    st.subheader("Create Patient")
    with st.form("create_patient_form"):
        full_name = st.text_input("Full Name")
        dob = st.date_input("Date of Birth", value=date(1985, 1, 1))
        sex = st.selectbox("Sex", ["female", "male", "other", "unknown"])
        external_id = st.text_input("External ID (optional)")
        created = st.form_submit_button("Create Patient")

    if created:
        payload = {
            "full_name": full_name,
            "date_of_birth": dob.isoformat(),
            "sex": sex,
            "external_id": external_id.strip() or None,
        }
        res = _api_post("/patients", json_body=payload)
        if res:
            st.success(f"Created patient {res['full_name']}")
            st.session_state["selected_patient_id"] = res["patient_id"]
            st.rerun()


def render_patient_page(patient_id: str, role: str) -> None:
    patient = _api_get(f"/patients/{patient_id}")
    if not patient:
        return

    st.subheader("AI Summary")
    st.warning("AI-generated from stored records. Verify before clinical use.")
    if role in ("admin", "doctor"):
        if st.button("Generate Summary"):
            with st.spinner("Generating summary..."):
                _api_post(f"/patients/{patient_id}/summary")
            st.rerun()

    # Fetch latest summary; 404 is expected when none exists yet.
    try:
        sum_resp = requests.get(
            f"{API_BASE_URL}/patients/{patient_id}/summary",
            headers=_auth_headers(),
            timeout=15,
        )
        if sum_resp.ok:
            summary_data = sum_resp.json()
            st.caption(f"Model: {summary_data['model']} | Generated: {summary_data['generated_at']}")
            for sent in summary_data.get("sentences", []):
                cite_links = " ".join(
                    f"[cite](#item-{cid})" for cid in sent.get("cites", [])
                )
                st.markdown(f"- {sent['text']} {cite_links}")
        elif sum_resp.status_code == 404:
            st.info("No summary generated yet.")
        else:
            _show_api_error(sum_resp)
    except requests.RequestException as exc:
        st.error(f"Backend connection error: {exc}")

    if role in ("admin", "doctor"):
        if st.button("← Back to Patients"):
            st.session_state["selected_patient_id"] = None
            st.rerun()

    st.header(patient["full_name"])
    st.caption(f"DOB: {patient['date_of_birth']} | Sex: {patient['sex']} | ID: {patient['patient_id']}")

    alerts_data = _api_get(f"/patients/{patient_id}/alerts")
    alerts = alerts_data.get("items", []) if alerts_data else []
    st.subheader(f"Alerts ({len(alerts)})")
    if not alerts:
        st.info("No out-of-range lab alerts.")
    else:
        for alert in alerts:
            direction_label = "LOW" if alert["direction"] == "low" else "HIGH"
            bounds = f"{alert['ref_low']} - {alert['ref_high']}"
            st.warning(
                f"**[{direction_label}] {alert['test_name']}**: {alert['value']} {alert['unit']} "
                f"(ref: {bounds}, date: {alert['collected_on'] or 'Undated'}) — "
                f"[View in timeline](#item-{alert['item_id']})"
            )

    st.subheader("AI Summary")
    st.warning("AI-generated from stored records. Verify before clinical use.")
    if role in ("admin", "doctor"):
        if st.button("Generate Summary"):
            with st.spinner("Generating summary..."):
                _api_post(f"/patients/{patient_id}/summary")
            st.rerun()

    # Fetch latest summary; 404 is expected when none exists yet.
    try:
        sum_resp = requests.get(
            f"{API_BASE_URL}/patients/{patient_id}/summary",
            headers=_auth_headers(),
            timeout=15,
        )
        if sum_resp.ok:
            summary_data = sum_resp.json()
            st.caption(f"Model: {summary_data['model']} | Generated: {summary_data['generated_at']}")
            for sent in summary_data.get("sentences", []):
                cite_links = " ".join(
                    f"[cite](#item-{cid})" for cid in sent.get("cites", [])
                )
                st.markdown(f"- {sent['text']} {cite_links}")
        elif sum_resp.status_code == 404:
            st.info("No summary generated yet.")
        else:
            _show_api_error(sum_resp)
    except requests.RequestException as exc:
        st.error(f"Backend connection error: {exc}")

    if role in ("admin", "doctor"):
        st.subheader("Upload Document")
        uploaded = st.file_uploader(
            "Choose a PDF, PNG, or JPG file",
            type=["pdf", "png", "jpg", "jpeg"],
        )
        if uploaded is not None and st.button("Upload"):
            res = _api_post(
                f"/patients/{patient_id}/documents",
                files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")},
            )
            if res:
                doc_id = res["document_id"]
                with st.spinner("Processing document..."):
                    for _ in range(30):
                        status_data = _api_get(f"/documents/{doc_id}")
                        if status_data and status_data["status"] != "processing":
                            if status_data["status"] == "done":
                                st.success("Document processed.")
                            else:
                                st.error(f"Document failed: {status_data.get('error')}")
                            break
                        time.sleep(0.5)
                st.rerun()

    st.subheader("Documents")
    docs_data = _api_get(f"/patients/{patient_id}/documents")
    if docs_data:
        docs = docs_data.get("items", [])
        if not docs:
            st.info("No documents uploaded yet.")
        else:
            st.dataframe(
                [
                    {
                        "filename": d["filename"],
                        "status": d["status"],
                        "doc_type": d["doc_type"],
                        "pages": d["page_count"],
                        "uploaded_at": d["uploaded_at"],
                        "error": d["error"],
                    }
                    for d in docs
                ],
                use_container_width=True,
            )

    st.subheader("Unified Timeline")
    f_cols = st.columns(3)
    item_type_opt = f_cols[0].selectbox("Item Type", ["all", "lab", "medication", "diagnosis"])
    from_date = f_cols[1].date_input("From Date", value=None)
    to_date = f_cols[2].date_input("To Date", value=None)

    tl_params: dict = {}
    if item_type_opt != "all":
        tl_params["item_type"] = item_type_opt
    if from_date is not None:
        tl_params["from"] = from_date.isoformat()
    if to_date is not None:
        tl_params["to"] = to_date.isoformat()

    tl_data = _api_get(f"/patients/{patient_id}/timeline", params=tl_params)
    if tl_data:
        tl_items = tl_data.get("items", [])
        if not tl_items:
            st.info("No timeline items found.")
        else:
            for item in tl_items:
                d = item["data"]
                date_label = item["date"] or "Undated"
                if item["item_type"] == "lab":
                    summary = f"{d['test_name']}: {d['value']} {d['unit']}"
                elif item["item_type"] == "medication":
                    summary = f"{d['name']} ({d.get('dose') or ''}) {d.get('frequency') or ''}".strip()
                else:
                    summary = d["text"]
                st.markdown(f"<a id='item-{item['item_id']}'></a>", unsafe_allow_html=True)
                st.markdown(
                    f"- **[{item['item_type'].upper()}]** `{date_label}` — {summary} "
                    f"*(confidence: {item['confidence']:.2f}, status: {item['review_status']})*"
                )

    st.subheader("Lab Trend Chart")
    tests_data = _api_get(f"/patients/{patient_id}/labs/tests")
    if tests_data and tests_data.get("items"):
        test_items = tests_data["items"]
        labels = {f"{t['test_name']} ({t['key']}) [{t['count']}]": t["key"] for t in test_items}
        selected_label = st.selectbox("Select Lab Test", list(labels.keys()))
        selected_key = labels[selected_label]

        trend = _api_get(f"/patients/{patient_id}/labs/trend", params={"key": selected_key})
        if trend and trend.get("points"):
            pts = trend["points"]
            dates = [p["date"] for p in pts]
            values = [p["value"] for p in pts]
            ref_lows = [p["ref_low"] for p in pts if p["ref_low"] is not None]
            ref_highs = [p["ref_high"] for p in pts if p["ref_high"] is not None]

            out_of_range = [
                (p["ref_low"] is not None and p["value"] < p["ref_low"])
                or (p["ref_high"] is not None and p["value"] > p["ref_high"])
                for p in pts
            ]
            marker_colors = ["red" if oor else "steelblue" for oor in out_of_range]

            fig = go.Figure()
            if ref_lows and ref_highs:
                fig.add_hrect(
                    y0=min(ref_lows),
                    y1=max(ref_highs),
                    fillcolor="rgba(0, 180, 0, 0.12)",
                    line_width=0,
                    annotation_text="Reference Range",
                )
            fig.add_trace(
                go.Scatter(
                    x=dates,
                    y=values,
                    mode="lines+markers",
                    marker=dict(color=marker_colors, size=10),
                    name=trend["test_name"],
                )
            )
            fig.update_layout(
                title=f"{trend['test_name']} ({trend['unit']})",
                xaxis_title="Date",
                yaxis_title=trend["unit"],
            )
            st.plotly_chart(fig, use_container_width=True)
        elif trend:
            st.info("No dated points available for this lab test.")
    else:
        st.info("No lab tests available yet.")


def main() -> None:
    st.set_page_config(page_title="Unified Medical Records", layout="wide")

    if "access_token" not in st.session_state:
        render_login()
        return

    role = st.session_state.get("role", "")
    with st.sidebar:
        st.write(f"Signed in as: **{role}**")
        if role in ("admin", "doctor"):
            nav = st.radio("Navigation", ["Patients", "Review Queue"], key="nav_page")
        else:
            nav = "Patients"
        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()

    if role == "patient":
        render_patient_page(st.session_state["patient_id"], role)
    elif nav == "Review Queue":
        render_review_queue()
    else:
        selected = st.session_state.get("selected_patient_id")
        if selected:
            render_patient_page(selected, role)
        else:
            render_patient_list()


if __name__ == "__main__":
    main()
