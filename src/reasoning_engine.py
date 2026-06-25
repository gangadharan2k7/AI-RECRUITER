"""
Explainable AI engine: recruiter-friendly reasoning, strengths, risks, and recommendations.
"""

from typing import Any, Dict, List, Optional

from src.text_builder import JobIntelligence, get_candidate_full_text
from src.utils import safe_bool, safe_float, safe_int, days_since, parse_date, safe_get, safe_get_current_role


class ReasoningEngine:
    """Generate human-readable explanations for candidate rankings."""

    def generate(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        scores: Dict[str, Any],
        rank: int,
        total_candidates: int,
    ) -> Dict[str, Any]:
        """Generate full reasoning package for a candidate."""
        strengths = self._generate_strengths(candidate, job_intel, scores)
        risks = self._generate_risks(candidate, scores)
        skill_gaps = scores.get("skill_details", {}).get("core_skills_missing", [])
        recommendation = self._generate_recommendation(
            candidate, job_intel, scores, strengths, risks, skill_gaps, rank, total_candidates
        )
        reasoning = self._generate_reasoning_text(candidate, job_intel, scores, strengths, risks)
        confidence = self._compute_confidence(scores, candidate)

        return {
            "reasoning": reasoning,
            "strengths": strengths,
            "potential_risks": risks,
            "skill_gaps": skill_gaps,
            "overall_recommendation": recommendation,
            "confidence_score": round(confidence, 1),
        }

    def _generate_reasoning_text(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        scores: Dict[str, Any],
        strengths: List[str],
        risks: List[str],
    ) -> str:
        parts = []

        final = scores.get("final_score", 0)
        semantic = scores.get("semantic_score", 0)
        yoe = safe_get(candidate, "years_of_experience")
        role = safe_get_current_role(candidate)

        # Semantic match narrative
        if semantic >= 75:
            parts.append(f"Excellent semantic match with the role ({semantic:.0f}/100).")
        elif semantic >= 55:
            parts.append(f"Good semantic alignment with role requirements ({semantic:.0f}/100).")
        else:
            parts.append(f"Moderate semantic fit with the role ({semantic:.0f}/100).")

        # Experience narrative
        if yoe is not None:
            req = job_intel.required_experience_years
            exp_range = getattr(job_intel, "required_experience", {}) or {}
            exp_min = exp_range.get("min")
            exp_max = exp_range.get("max")
            yoe_f = safe_float(yoe)
            if exp_min and exp_max and exp_min <= yoe_f <= exp_max:
                parts.append(
                    f"{yoe_f:.1f} years of experience fits the {exp_min}-{exp_max} year target range."
                )
            elif req and yoe_f >= req:
                parts.append(
                    f"{yoe_f:.1f} years of experience meets the {req:.0f}+ year requirement."
                )
            elif req:
                parts.append(
                    f"{yoe_f:.1f} years of experience (role requires ~{req:.0f} years)."
                )
            else:
                parts.append(f"{yoe_f:.1f} years of relevant experience.")

        # Domain expertise from experience details
        matched_domains = scores.get("experience_details", {}).get("matched_domains", [])
        if matched_domains:
            domain_str = ", ".join(d.replace("_", " ") for d in matched_domains[:4])
            parts.append(f"Demonstrates expertise in {domain_str}.")

        # Production ML signal
        exp_details = scores.get("experience_details", {})
        if exp_details.get("domain_experience_score", 0) >= 60:
            parts.append("Strong production ML and systems experience signals.")
        elif exp_details.get("product_experience_score", 0) >= 60:
            parts.append("Product company experience aligns with role context.")

        # Behavioral signals
        beh_details = scores.get("behavior_details", {})
        beh_parts = []
        if beh_details.get("open_to_work"):
            beh_parts.append("open to work")
        avail = beh_details.get("availability_score", 0)
        if avail >= 70:
            beh_parts.append("high availability")
        eng = beh_details.get("engagement_score", 0)
        if eng >= 65:
            beh_parts.append("strong recruiter engagement")
        github = beh_details.get("github_activity_score", 0)
        if github >= 60:
            beh_parts.append("active GitHub presence")
        if beh_parts:
            parts.append(
                f"Platform signals: {', '.join(beh_parts)}."
            )

        # Skill match
        skill_details = scores.get("skill_details", {})
        core_matched = skill_details.get("core_skills_matched", [])
        if core_matched:
            parts.append(
                f"Core skills matched: {', '.join(core_matched[:5])}."
            )

        # Top strength highlight
        if strengths:
            parts.append(f"Key strength: {strengths[0]}.")

        # Risk note if significant
        if risks and scores.get("final_score", 0) < 70:
            parts.append(f"Note: {risks[0]}.")

        if not parts:
            parts.append(
                f"{role} scored {final:.1f}/100 overall based on semantic, "
                "experience, behavioral, and skill analysis."
            )

        return " ".join(parts)

    def _generate_strengths(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        scores: Dict[str, Any],
    ) -> List[str]:
        strengths = []

        if scores.get("semantic_score", 0) >= 70:
            strengths.append("Strong semantic alignment with job requirements")

        yoe = safe_float(safe_get(candidate, "years_of_experience"), 0)
        req = job_intel.required_experience_years
        exp_range = getattr(job_intel, "required_experience", {}) or {}
        exp_max = exp_range.get("max")
        if req and yoe >= req:
            strengths.append(f"Meets experience requirement ({yoe:.1f} years)")

        exp = scores.get("experience_details", {})
        if exp.get("leadership_score", 0) >= 60:
            strengths.append("Leadership and mentoring experience")
        if exp.get("career_growth_score", 0) >= 65:
            strengths.append("Demonstrated career progression")
        if exp.get("product_experience_score", 0) >= 60:
            strengths.append("Product company background")
        domains = exp.get("matched_domains", [])
        if "production_deployment" in domains:
            strengths.append("Production ML deployment experience")
        if "recommendation_search_ranking" in domains:
            strengths.append("Search, ranking, or recommendation systems expertise")
        if "retrieval_systems" in domains:
            strengths.append("Retrieval and vector search experience")
        if "llm_engineering" in domains:
            strengths.append("LLM engineering experience")

        beh = scores.get("behavior_details", {})
        if beh.get("open_to_work"):
            strengths.append("Currently open to new opportunities")
        if beh.get("engagement_score", 0) >= 70:
            strengths.append("High recruiter engagement on platform")
        if beh.get("github_activity_score", 0) >= 70:
            strengths.append("Strong open-source activity")
        if beh.get("interview_completion_rate", 0) >= 0.8:
            strengths.append("High interview completion rate")

        skill = scores.get("skill_details", {})
        adjacent = skill.get("adjacent_skills", [])
        if adjacent:
            strengths.append(f"Adjacent skills: {', '.join(adjacent[:3])}")
        transferable = skill.get("transferable_skills", [])
        if transferable:
            strengths.append(f"Transferable skills identified")

        if skill.get("skill_strength") == "strong":
            strengths.append("Strong core skill match")

        return strengths[:8]

    def _generate_risks(
        self,
        candidate: Dict[str, Any],
        scores: Dict[str, Any],
    ) -> List[str]:
        risks = []

        beh = scores.get("behavior_details", {})
        if not beh.get("open_to_work"):
            risks.append("Not currently flagged as open to work")
        notice = beh.get("notice_period_days", 30)
        if notice > 60:
            risks.append(f"Long notice period ({notice} days)")
        days_active = beh.get("days_since_active")
        if days_active is not None and days_active > 90:
            risks.append(f"Inactive on platform ({days_active} days since last activity)")
        if beh.get("recruiter_response_rate", 1) < 0.3:
            risks.append("Low recruiter response rate")
        if beh.get("inactive_penalty", 0) > 10:
            risks.append("Platform inactivity penalty applied")

        exp = scores.get("experience_details", {})
        yoe = exp.get("years_of_experience", 0)
        if scores.get("experience_score", 0) < 40:
            risks.append("Limited relevant experience depth")

        if scores.get("semantic_score", 0) < 45:
            risks.append("Weak semantic match with role requirements")

        gaps = scores.get("skill_details", {}).get("core_skills_missing", [])
        if len(gaps) >= 3:
            risks.append(f"Multiple skill gaps: {', '.join(gaps[:3])}")

        if scores.get("skill_score", 0) < 35:
            risks.append("Low skill alignment score")

        return risks[:6]

    def _extract_job_title(self, job_intel: JobIntelligence) -> str:
        if not job_intel or not job_intel.raw_text:
            return "role"
        first_line = job_intel.raw_text.strip().split("\n")[0].strip()
        title = first_line
        if " - " in title:
            title = title.split(" - ")[0]
        elif ":" in title:
            title = title.split(":")[0]
        title = title.strip()
        if not title or len(title) > 60:
            return "role"
        return title

    def _generate_recommendation(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        scores: Dict[str, Any],
        strengths: List[str],
        risks: List[str],
        skill_gaps: List[str],
        rank: int,
        total: int,
    ) -> str:
        """Generate a personalized hire recommendation based on individual fit signals."""
        final = scores.get("final_score", 0)
        semantic = scores.get("semantic_score", 0)
        experience = scores.get("experience_score", 0)
        skill = scores.get("skill_score", 0)
        behavior = scores.get("behavior_score", 0)

        # Candidate details
        candidate_id = safe_get(candidate, "candidate_id", "CAND")
        current_role = safe_get_current_role(candidate)

        if " | " in current_role:
            current_role = current_role.split(" | ")[0]
        elif " - " in current_role:
            current_role = current_role.split(" - ")[0]
        current_role = current_role.strip()
        yoe = safe_float(safe_get(candidate, "years_of_experience"), 0.0)
        
        # Redrob behavioral signals
        redrob_signals = safe_get(candidate, "redrob_signals") or {}
        profile_completeness_score = redrob_signals.get("profile_completeness_score") or scores.get("behavior_details", {}).get("profile_completeness_score", 50.0)
        recruiter_response_rate = redrob_signals.get("recruiter_response_rate") or scores.get("behavior_details", {}).get("recruiter_response_rate", 0.5)
        github_activity_score = redrob_signals.get("github_activity_score") or scores.get("behavior_details", {}).get("github_activity_score", 30.0)
        search_appearance_30d = redrob_signals.get("search_appearance_30d") or 0
        saved_by_recruiters_30d = redrob_signals.get("saved_by_recruiters_30d") or 0
        interview_completion_rate = redrob_signals.get("interview_completion_rate") or scores.get("behavior_details", {}).get("interview_completion_rate", 0.5)
        offer_acceptance_rate = redrob_signals.get("offer_acceptance_rate") or 0.5
        open_to_work_flag = redrob_signals.get("open_to_work_flag") or scores.get("behavior_details", {}).get("open_to_work", False)
        notice_period_days = redrob_signals.get("notice_period_days") or scores.get("behavior_details", {}).get("notice_period_days", 30)
        last_active_date = redrob_signals.get("last_active_date")

        # Job Match Signals
        target_role = self._extract_job_title(job_intel)
        target_role_lower = target_role.lower()
        current_role_lower = current_role.lower()
        
        headline = str(safe_get(candidate, "headline", ""))
        headline_lower = headline.lower()

        role_relevance = 50.0
        if any(part in current_role_lower or part in headline_lower for part in target_role_lower.split()):
            role_relevance += 25.0
        if semantic >= 75:
            role_relevance += 25.0
        elif semantic >= 55:
            role_relevance += 15.0
        role_relevance = min(100.0, role_relevance)

        exp_details = scores.get("experience_details", {})
        career_growth = exp_details.get("career_growth_score", 50.0)
        career_relevance = min(100.0, max(0.0, (career_growth + experience) / 2.0))
        skill_relevance = skill
        experience_relevance = experience
        semantic_alignment = semantic

        # Confidence Score
        confidence_score = self._compute_confidence(scores, candidate)

        # 1. Recommendation Categories
        if final >= 90:
            category = "Exceptional Match"
            scale_text = "Strongly Recommended for Immediate Recruiter Review"
        elif final >= 80:
            category = "Strong Hire"
            scale_text = "Excellent alignment with role requirements and candidate availability"
        elif final >= 70:
            category = "Recommended"
            scale_text = "Good overall fit with minor gaps that can likely be addressed"
        elif final >= 60:
            category = "Consider"
            scale_text = "Moderate fit with promising qualifications that warrant recruiter review"
        elif final >= 50:
            category = "Selected"
            scale_text = "Candidate demonstrates meaningful alignment with the role and should proceed for further evaluation"
        elif final >= 40:
            category = "Potential Match"
            scale_text = "Candidate shows some relevant strengths and may be suitable for future opportunities or additional review"
        else:
            category = "Future Opportunity"
            scale_text = "Current alignment is limited, but certain transferable skills or experience may be valuable for other roles"

        # Unique variant selector per candidate
        def get_variant_idx(cid: str, num_variants: int) -> int:
            try:
                return sum(ord(c) for c in cid) % num_variants
            except Exception:
                return 0
        v_idx = get_variant_idx(candidate_id, 3)

        # Sentence 1: Mention current role and experience
        yoe_str = f"{yoe:.1f}" if yoe > 0 else "some"

        # Sentence 2: Mention semantic fit & strongest strengths
        candidate_skills_raw = safe_get(candidate, "skills", []) or []
        candidate_skills_lower = []
        for s in candidate_skills_raw:
            if isinstance(s, dict):
                val = s.get("name") or s.get("skill") or s.get("title") or str(s)
                candidate_skills_lower.append(str(val).lower())
            elif s is not None:
                candidate_skills_lower.append(str(s).lower())

        full_text_lower = get_candidate_full_text(candidate)
        matched_domains = exp_details.get("matched_domains", [])

        tech_strengths = []
        if "retrieval_systems" in matched_domains or any(x in candidate_skills_lower for x in ["retrieval", "vector search", "semantic search"]):
            tech_strengths.append("retrieval systems")
        if "recommendation_search_ranking" in matched_domains or any(x in candidate_skills_lower for x in ["ranking", "ranking systems"]):
            tech_strengths.append("ranking systems")
        if any(x in candidate_skills_lower or x in full_text_lower for x in ["recommendation", "recommender", "recommendation systems"]):
            tech_strengths.append("recommendation engines")
        if "llm_engineering" in matched_domains or any(x in candidate_skills_lower for x in ["llm", "rag", "transformers", "generative ai"]):
            tech_strengths.append("LLM engineering")
        if any(x in candidate_skills_lower or x in full_text_lower for x in ["faiss", "pinecone", "milvus", "qdrant", "vector database", "vector databases"]):
            tech_strengths.append("vector databases")
        if "python" in candidate_skills_lower:
            tech_strengths.append("Python programming")
        if exp_details.get("product_experience_score", 0) >= 60:
            tech_strengths.append("product-focused engineering")
        if github_activity_score >= 65:
            tech_strengths.append("active open-source contributions")

        # Fallback to key skills if not enough specific domains are matched
        if len(tech_strengths) < 2:
            for skill_item in candidate_skills_raw:
                if len(tech_strengths) >= 3:
                    break
                if isinstance(skill_item, dict):
                    skill_val = skill_item.get("name") or skill_item.get("skill") or skill_item.get("title") or str(skill_item)
                else:
                    skill_val = str(skill_item)
                skill_clean = skill_val.replace("_", " ").lower()
                if skill_clean not in tech_strengths:
                    tech_strengths.append(skill_clean)

        strengths_str = ""
        if len(tech_strengths) >= 3:
            strengths_str = f"{tech_strengths[0]}, {tech_strengths[1]}, and {tech_strengths[2]}"
        elif len(tech_strengths) == 2:
            strengths_str = f"{tech_strengths[0]} and {tech_strengths[1]}"
        elif len(tech_strengths) == 1:
            strengths_str = tech_strengths[0]

        # Sentence 3: Mention behavioral strengths
        beh_strengths = []
        if open_to_work_flag:
            beh_strengths.append("active job-seeking behavior")
        if recruiter_response_rate >= 0.7:
            beh_strengths.append("strong recruiter engagement signals")
        if interview_completion_rate >= 0.8:
            beh_strengths.append("high interview completion rate")
        if saved_by_recruiters_30d >= 8 or search_appearance_30d >= 30:
            beh_strengths.append("frequently discovered by recruiters")

        # Sentence 4: Mention risks / minor gaps
        days_since_active = scores.get("behavior_details", {}).get("days_since_active")
        req_yoe = job_intel.required_experience_years
        exp_range = getattr(job_intel, "required_experience", {}) or {}
        exp_min = exp_range.get("min")
        exp_max = exp_range.get("max")

        risks_list = []
        if notice_period_days > 60:
            risks_list.append(f"long notice period ({notice_period_days} days)")
        if days_since_active is not None and days_since_active > 90:
            risks_list.append("limited recent activity")
        if recruiter_response_rate < 0.3:
            risks_list.append("low recruiter response rate")
        if "retrieval_systems" not in matched_domains and "recommendation_search_ranking" not in matched_domains:
            risks_list.append("missing retrieval/ranking experience")
        if exp_min is not None and exp_max is not None:
            if yoe < exp_min:
                risks_list.append("experience below desired range")
            elif yoe > exp_max + 3:
                risks_list.append("experience above desired range")
        elif req_yoe is not None:
            if yoe < req_yoe:
                risks_list.append("experience below desired range")
            elif yoe > req_yoe + 5:
                risks_list.append("experience above desired range")
        if semantic < 50:
            risks_list.append("weak semantic match")

        # Sentence Builder by Category
        if category in ("Exceptional Match", "Strong Hire", "Recommended", "Consider"):
            if v_idx == 0:
                s1 = f"{current_role} with {yoe_str} years of relevant experience."
            elif v_idx == 1:
                s1 = f"{current_role} with {yoe_str} years of experience."
            else:
                s1 = f"{current_role} offering {yoe_str} years of professional experience."
                
            s2_variants = []
            if strengths_str:
                s2_variants.append(f"{scale_text}. Demonstrates excellent alignment with the {target_role} role, particularly in {strengths_str}.")
                s2_variants.append(f"{scale_text}. Shows outstanding alignment with the {target_role} requirements, with key strengths in {strengths_str}.")
                s2_variants.append(f"{scale_text}. Aligns exceptionally well with the {target_role} profile, exhibiting solid skills in {strengths_str}.")
            else:
                s2_variants.append(f"{scale_text}. Demonstrates excellent alignment with the {target_role} requirements.")
                s2_variants.append(f"{scale_text}. Shows outstanding alignment with the {target_role} role.")
                s2_variants.append(f"{scale_text}. Aligns exceptionally well with the {target_role} profile.")
            s2 = s2_variants[v_idx % len(s2_variants)]
            
            s3 = ""
            if beh_strengths:
                beh_str = ", ".join(beh_strengths[:3])
                s3_variants = [
                    f"Shows {beh_str}.",
                    f"Demonstrates {beh_str}.",
                    f"Platform engagement signals show {beh_str}."
                ]
                s3 = s3_variants[v_idx % len(s3_variants)]

            s4 = ""
            if risks_list:
                risk_str = ", ".join(risks_list[:3])
                s4_variants = [
                    f"Minor gaps include {risk_str}, which can likely be addressed.",
                    f"On the other hand, {risk_str} may require further verification.",
                    f"Further evaluation is recommended regarding {risk_str}."
                ]
                s4 = s4_variants[v_idx % len(s4_variants)]

        elif category == "Selected":
            s1 = f"{current_role} with {yoe_str} years of experience."
            s2 = "Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals."
            s3 = f"Recruiter review is recommended to further evaluate {strengths_str or 'technical capabilities'}."
            s4 = ""
            
        elif category == "Potential Match":
            s1 = f"{current_role} with relevant experience in {strengths_str or 'software engineering'}."
            s2 = f"While alignment with {target_role} requirements is moderate, transferable technical skills make the profile worthy of consideration for related opportunities."
            s3 = ""
            s4 = ""
            
        else: # Future Opportunity
            s1 = f"{current_role} offering strong domain expertise."
            s2 = f"Current alignment with the role's {target_role} requirements is limited, though the profile may be suitable for alternative positions requiring similar foundational or transferable skills."
            s3 = ""
            s4 = ""

        # Sentence 5: Mention confidence score
        if confidence_score > 85:
            s5 = "High confidence recommendation."
        elif confidence_score >= 70:
            s5 = "Moderate confidence recommendation."
        else:
            s5 = "Recommendation should be validated through recruiter review."

        # Assemble final output
        parts = [s1, s2]
        if s3:
            parts.append(s3)
        if s4 and category not in ("Future Opportunity", "Potential Match", "Selected"):
            parts.append(s4)
        parts.append(s5)

        return f"{category} — " + " ".join(p.strip() for p in parts)

    def _compute_confidence(
        self, scores: Dict[str, Any], candidate: Dict[str, Any]
    ) -> float:
        """Confidence based on data completeness and score consistency."""
        base = 50.0

        # Profile completeness boosts confidence
        completeness = scores.get("behavior_details", {}).get(
            "profile_completeness_score", 50
        )
        base += (completeness - 50) * 0.2

        # Consistent high scores across dimensions
        dims = [
            scores.get("semantic_score", 0),
            scores.get("behavior_score", 0),
            scores.get("experience_score", 0),
            scores.get("skill_score", 0),
        ]
        if dims:
            spread = max(dims) - min(dims)
            if spread < 20:
                base += 15
            elif spread < 35:
                base += 8
            else:
                base -= 5

        # Rich profile data
        if safe_get(candidate, "summary"):
            base += 5
        if safe_get(candidate, "skills"):
            base += 5
        if safe_get(candidate, "career_history"):
            base += 5

        return min(95.0, max(30.0, base))
