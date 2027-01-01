
"""Visual design system for Machina CAD De-ID Studio."""

import streamlit as st


def apply_theme():

    st.markdown(
        """
        <style>

        .stApp {
            background-color: #0b1523;
            color: #e2e8f0;
        }

        .block-container {
            max-width: 1440px;
            padding-top: 2rem;
            padding-bottom: 3rem;
        }

        [data-testid="stSidebar"] {
            background-color: #101e2e;
            border-right: 1px solid #263649;
        }

        [data-testid="stHeader"] {
            background-color: #0b1523;
        }

        [data-testid="stMetric"] {
            background: #142335;
            border: 1px solid #263649;
            border-radius: 14px;
            padding: 18px;
            min-height: 110px;
        }

        [data-testid="stMetricValue"] {
            color: #5eead4;
            font-weight: 650;
        }

        [data-testid="stMetricLabel"] {
            color: #94a3b8;
        }

        [data-testid="stFileUploaderDropzone"] {
            background-color: #142335;
            border: 1px dashed #3d5369;
            border-radius: 14px;
            padding: 24px;
        }

        [data-testid="stExpander"] {
            border: 1px solid #263649;
            border-radius: 12px;
        }

        .stButton button {
            border-radius: 9px;
            font-weight: 600;
            min-height: 42px;
        }

        .stDownloadButton button {
            border-radius: 9px;
            font-weight: 600;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 18px;
            border-bottom: 1px solid #263649;
        }

        .stTabs [data-baseweb="tab"] {
            height: 50px;
            font-weight: 600;
        }

        .machina-hero {
            background: linear-gradient(
                120deg,
                #142335,
                #123b42
            );
            border: 1px solid #294854;
            border-radius: 18px;
            padding: 32px;
            margin-bottom: 24px;
        }

        .machina-eyebrow {
            color: #5eead4;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 3px;
            margin-bottom: 12px;
        }

        .machina-hero h1 {
            color: #f8fafc;
            font-size: clamp(2rem, 4vw, 3rem);
            letter-spacing: -1.5px;
            margin: 0 0 12px 0;
        }

        .machina-hero p {
            color: #b6c7d6;
            font-size: 16px;
            line-height: 1.6;
            margin: 0;
        }

        @media (max-width: 650px) {

            .machina-hero {
                padding: 22px;
            }

            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

        }


        [data-testid="stSidebar"] [data-testid="stRadio"] label {
            padding: 8px 10px;
            border-radius: 8px;
            border: 1px solid transparent;
            transition: background-color 0.15s ease;
        }

        [data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
            background: #1b2d41;
        }

        [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
            background: #163b40;
            border-color: #28736f;
        }

</style>
        """,
        unsafe_allow_html=True,
    )


def render_hero():

    st.markdown(
        '<div class="machina-hero">'
        '<div class="machina-eyebrow">'
        'MACHINA / ENGINEERING PRIVACY'
        '</div>'
        '<h1>De-ID Studio</h1>'
        '<p>'
        'Protect sensitive identifiers. '
        'Preserve engineering data. '
        'Validate before sharing.'
        '</p>'
        '</div>',
        unsafe_allow_html=True,
    )
