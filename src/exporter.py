"""
Export ranked results to CSV and Excel formats.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from src.utils import logger, OUTPUTS_DIR


def _serialize_list(value: Any) -> str:
    """Convert list to semicolon-separated string for export."""
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return str(value)


def _col_or_empty(df: pd.DataFrame, column: str, default=""):
    """Safely get a DataFrame column or return a default Series."""
    if column in df.columns:
        return df[column]
    return pd.Series([default] * len(df), index=df.index)


def _build_export_df(df: pd.DataFrame, include_extended: bool = False) -> pd.DataFrame:
    """Build export-ready DataFrame with required and optional columns."""
    export = pd.DataFrame()
    export["candidate_id"] = df["candidate_id"]
    export["rank"] = df["rank"]
    export["score"] = df["final_score"].round(2)
    export["profile_headline"] = _col_or_empty(df, "profile_headline")
    export["current_role"] = _col_or_empty(df, "current_role")
    export["years_of_experience"] = _col_or_empty(df, "years_of_experience", default=None)
    export["reasoning"] = df["reasoning"]

    if include_extended:
        export["semantic_score"] = df.get("semantic_score", pd.Series([None] * len(df)))
        export["behavior_score"] = df.get("behavior_score", pd.Series([None] * len(df)))
        export["experience_score"] = df.get("experience_score", pd.Series([None] * len(df)))
        export["skill_score"] = df.get("skill_score", pd.Series([None] * len(df)))
        export["confidence_score"] = df.get("confidence_score", pd.Series([None] * len(df)))
        export["overall_recommendation"] = df.get(
            "overall_recommendation", pd.Series([""] * len(df))
        )
        export["strengths"] = df.get("strengths", pd.Series([[]] * len(df))).apply(
            _serialize_list
        )
        export["skill_gaps"] = df.get("skill_gaps", pd.Series([[]] * len(df))).apply(
            _serialize_list
        )
        export["potential_risks"] = _col_or_empty(df, "potential_risks", default=[]).apply(
            _serialize_list
        )

    return export


def export_submission_csv(
    df: pd.DataFrame,
    output_path: Union[str, Path],
) -> Path:
    """Export hackathon submission format: candidate_id, rank, score, reasoning."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    export_df = _build_export_df(df, include_extended=False)
    export_df.to_csv(path, index=False, encoding="utf-8")
    logger.info("Exported submission CSV to %s (%d rows)", path, len(export_df))
    return path


def export_ranked_csv(
    df: pd.DataFrame,
    output_path: Union[str, Path],
    include_extended: bool = True,
) -> Path:
    """Export ranked candidates to CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    export_df = _build_export_df(df, include_extended=include_extended)
    export_df.to_csv(path, index=False, encoding="utf-8")
    logger.info("Exported CSV to %s (%d rows)", path, len(export_df))
    return path


def export_ranked_excel(
    df: pd.DataFrame,
    output_path: Union[str, Path],
    include_extended: bool = True,
) -> Path:
    """Export ranked candidates to Excel with formatting."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    export_df = _build_export_df(df, include_extended=include_extended)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        export_df.to_excel(writer, sheet_name="Ranked Candidates", index=False)

        # Score breakdown sheet
        if "score_breakdown" in df.columns:
            breakdown_rows = []
            for _, row in df.iterrows():
                bd = row.get("score_breakdown")
                if isinstance(bd, dict):
                    breakdown_rows.append({
                        "candidate_id": row["candidate_id"],
                        "rank": row["rank"],
                        "semantic": bd.get("semantic"),
                        "behavior": bd.get("behavior"),
                        "experience": bd.get("experience"),
                        "skill": bd.get("skill"),
                        "final_score": row["final_score"],
                    })
            if breakdown_rows:
                pd.DataFrame(breakdown_rows).to_excel(
                    writer, sheet_name="Score Breakdown", index=False
                )

    logger.info("Exported Excel to %s (%d rows)", path, len(export_df))
    return path


def get_csv_bytes(df: pd.DataFrame, include_extended: bool = True) -> bytes:
    """Return CSV content as bytes for Streamlit download."""
    export_df = _build_export_df(df, include_extended=include_extended)
    return export_df.to_csv(index=False, encoding="utf-8").encode("utf-8")


def get_excel_bytes(df: pd.DataFrame, include_extended: bool = True) -> bytes:
    """Return Excel content as bytes for Streamlit download."""
    from io import BytesIO
    buffer = BytesIO()
    export_df = _build_export_df(df, include_extended=include_extended)
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        export_df.to_excel(writer, sheet_name="Ranked Candidates", index=False)
    buffer.seek(0)
    return buffer.read()
