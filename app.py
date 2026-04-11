import streamlit as st
import anthropic
import base64

client = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])

st.set_page_config(page_title="AI Fishing Advisor 🎣", page_icon="🎣")
st.title("🎣 AI Fishing Advisor")
st.caption("Built for parents and kids who'd rather fish than Google")

tab1, tab2, tab3 = st.tabs(["Fishing Advisor", "Fish Identifier", "Fishing Log"])

with tab1:
    st.subheader("Get your fishing game plan")
    col1, col2 = st.columns(2)
    with col1:
        location = st.text_input("Location (lake, river, etc.)", placeholder="e.g. Lake Gaston, NC")
        time_of_day = st.selectbox("Time of day", ["Morning", "Afternoon", "Evening", "Night"])
        weather = st.selectbox("Weather", ["Sunny", "Cloudy", "Overcast", "Light Rain", "Windy"])
    with col2:
        water_temp = st.text_input("Water temp (optional)", placeholder="e.g. 68°F")
        target_fish = st.text_input("Target fish (optional)", placeholder="e.g. Bass, Catfish")
        kid_mode = st.toggle("🧒 Kid Mode", help="Explains advice in simple terms for young anglers")

    if st.button("Get Fishing Advice 🎣", type="primary"):
        with st.spinner("Asking the AI fishing expert..."):
            prompt = f"""You are an expert fishing guide. A {'child' if kid_mode else 'angler'} needs fishing advice.

Conditions:
- Location: {location or 'Not specified'}
- Time: {time_of_day}
- Weather: {weather}
- Water temp: {water_temp or 'Unknown'}
- Target fish: {target_fish or 'Any'}

Provide:
1. **Best fish to target** given these conditions
2. **Top 3 lures/baits to use** and why
3. **Where to cast** (structure, depth, shore vs boat)
4. **Strategy tips** for these exact conditions
5. **Is today a good fishing day?** Rate it 1-10 with explanation

{'Use very simple language a child aged 6-10 can understand. Use fun comparisons and analogies. Keep it exciting!' if kid_mode else 'Be specific and technical where helpful.'}"""

            response = client.messages.create(
                model="claude-opus-4-5",
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}]
            )
            st.markdown(response.content[0].text)

with tab2:
    st.subheader("What did you catch?")
    uploaded_file = st.file_uploader("Upload a photo of your fish", type=["jpg", "jpeg", "png"])
    if uploaded_file:
        st.image(uploaded_file, caption="Your catch", use_container_width=True)
        if st.button("Identify this fish 🔍", type="primary"):
            with st.spinner("Analyzing your catch..."):
                image_data = base64.standard_b64encode(uploaded_file.read()).decode("utf-8")
                response = client.messages.create(
                    model="claude-opus-4-5",
                    max_tokens=500,
                    messages=[{"role": "user", "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": uploaded_file.type, "data": image_data}},
                        {"type": "text", "text": "Identify this fish. Include: species name, fun facts, average size/weight, whether it's good to eat, and if there are any common regulations around keeping it. Keep it fun and engaging!"}
                    ]}]
                )
                st.markdown(response.content[0].text)

with tab3:
    st.subheader("Track your catches")
    if "log" not in st.session_state:
        st.session_state.log = []

    with st.form("log_form"):
        col1, col2 = st.columns(2)
        with col1:
            log_date = st.date_input("Date")
            log_location = st.text_input("Location")
            log_fish = st.text_input("Fish caught")
        with col2:
            log_bait = st.text_input("Bait/lure used")
            log_weather = st.selectbox("Weather", ["Sunny", "Cloudy", "Overcast", "Rain", "Windy"])
            log_notes = st.text_input("Notes")
        submitted = st.form_submit_button("Log this catch 📝")
        if submitted and log_fish:
            st.session_state.log.append({
                "Date": log_date, "Location": log_location,
                "Fish": log_fish, "Bait": log_bait,
                "Weather": log_weather, "Notes": log_notes
            })
            st.success("Catch logged!")

    if st.session_state.log:
        st.dataframe(st.session_state.log, use_container_width=True)
        if st.button("Find patterns in my log 🧠", type="primary"):
            with st.spinner("Analyzing your fishing patterns..."):
                log_text = "\n".join([str(entry) for entry in st.session_state.log])
                response = client.messages.create(
                    model="claude-opus-4-5",
                    max_tokens=500,
                    messages=[{"role": "user", "content": f"Analyze these fishing log entries and find patterns. What conditions lead to the best catches? Give actionable advice.\n\n{log_text}"}]
                )
                st.markdown(response.content[0].text)