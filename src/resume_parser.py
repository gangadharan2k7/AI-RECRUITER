"""
Resume Parser Module
Handles multi-format parsing, text extraction, and candidate information extraction from resumes.
Supports: PDF, DOCX, TXT, RTF, and other text-based formats.
"""

import re
import io
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

try:
    import PyPDF2
    import pdfplumber
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

try:
    from src.semantic_engine import SemanticEngine
    SEMANTIC_AVAILABLE = True
except ImportError:
    SEMANTIC_AVAILABLE = False


class ResumeParser:
    """Parse resumes and extract candidate information from multiple formats."""
    
    def __init__(self):
        self.skill_keywords = self._load_skill_keywords()
        self.education_keywords = self._load_education_keywords()
        
    def _load_skill_keywords(self) -> List[str]:
        """Load common skill keywords for extraction."""
        return [
            # Programming Languages
            "python", "java", "javascript", "typescript", "c++", "c#", "ruby", "go", "rust", "swift", "kotlin",
            "php", "scala", "r", "matlab", "perl", "shell", "bash", "sql", "nosql",
            # Web Technologies
            "html", "css", "react", "angular", "vue", "node.js", "django", "flask", "spring", "express",
            "jquery", "bootstrap", "tailwind", "sass", "less", "webpack", "babel",
            # Databases
            "mysql", "postgresql", "mongodb", "redis", "elasticsearch", "cassandra", "oracle", "sql server",
            "dynamodb", "firebase", "supabase",
            # Cloud & DevOps
            "aws", "azure", "gcp", "docker", "kubernetes", "jenkins", "gitlab", "github", "terraform",
            "ansible", "chef", "puppet", "circleci", "travis ci",
            # Data & AI
            "machine learning", "deep learning", "tensorflow", "pytorch", "keras", "scikit-learn",
            "pandas", "numpy", "spark", "hadoop", "kafka", "airflow", "nlp", "computer vision",
            "data science", "data analysis", "statistics", "a/b testing",
            # Tools & Platforms
            "git", "jira", "confluence", "figma", "sketch", "postman", "swagger", "linux", "unix",
            # Soft Skills
            "leadership", "communication", "teamwork", "problem solving", "agile", "scrum", "project management"
        ]
    
    def _load_education_keywords(self) -> List[str]:
        """Load education keywords."""
        return [
            "bachelor", "master", "phd", "doctorate", "mba", "b.tech", "m.tech", "b.sc", "m.sc",
            "b.e", "m.e", "bca", "mca", "diploma", "certification", "degree", "university", "college"
        ]
    
    def parse_file(self, file_bytes: bytes, filename: str) -> Dict[str, Any]:
        """
        Parse resume file and extract candidate information.
        Supports PDF, DOCX, TXT, RTF, and other text-based formats.
        
        Args:
            file_bytes: File content as bytes
            filename: Original filename with extension
                
        Returns:
            Dictionary with extracted candidate information
        """
        # Determine file type and extract text
        text = self._extract_text_from_file(file_bytes, filename)
        
        if not text or len(text.strip()) < 50:
            raise ValueError(f"Could not extract sufficient text from {filename}. The file may be corrupted or image-based.")
        
        # Extract information
        candidate = {
            "filename": filename,
            "file_type": Path(filename).suffix.lower(),
            "raw_text": text,
            "name": self._extract_name(text),
            "email": self._extract_email(text),
            "phone": self._extract_phone(text),
            "skills": self._extract_skills(text),
            "experience_years": self._extract_experience_years(text),
            "education": self._extract_education(text),
            "current_role": self._extract_current_role(text),
            "current_company": self._extract_company(text),
            "location": self._extract_location(text),
            "summary": self._extract_summary(text),
        }
        
        return candidate
    
    def _extract_text_from_file(self, file_bytes: bytes, filename: str) -> str:
        """Extract text from various file formats."""
        file_ext = Path(filename).suffix.lower()
        
        # PDF files
        if file_ext == '.pdf':
            return self._extract_text_from_pdf(file_bytes)
        
        # DOCX files
        elif file_ext == '.docx':
            return self._extract_text_from_docx(file_bytes)
        
        # TXT files
        elif file_ext == '.txt':
            return self._extract_text_from_txt(file_bytes)
        
        # RTF files
        elif file_ext == '.rtf':
            return self._extract_text_from_rtf(file_bytes)
        
        # Other formats - try as text
        else:
            try:
                return self._extract_text_from_txt(file_bytes)
            except Exception:
                raise ValueError(f"Unsupported file format: {file_ext}. Supported formats: PDF, DOCX, TXT, RTF")
    
    def _extract_text_from_pdf(self, pdf_bytes: bytes) -> str:
        """Extract text from PDF using multiple methods."""
        if not PDF_AVAILABLE:
            raise ImportError("PDF parsing libraries not installed. Install PyPDF2 and pdfplumber.")
        
        text = ""
        
        # Method 1: Try pdfplumber (better for complex PDFs)
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
        except Exception as e:
            pass
        
        # Method 2: Fallback to PyPDF2
        if not text or len(text.strip()) < 50:
            try:
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
                for page in pdf_reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            except Exception as e:
                pass
        
        return text.strip()
    
    def _extract_text_from_docx(self, docx_bytes: bytes) -> str:
        """Extract text from DOCX file."""
        if not DOCX_AVAILABLE:
            raise ImportError("DOCX parsing library not installed. Install python-docx.")
        
        try:
            doc = Document(io.BytesIO(docx_bytes))
            text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
            return text.strip()
        except Exception as e:
            raise ValueError(f"Failed to parse DOCX file: {str(e)}")
    
    def _extract_text_from_txt(self, txt_bytes: bytes) -> str:
        """Extract text from TXT file."""
        try:
            # Try UTF-8 first
            return txt_bytes.decode('utf-8').strip()
        except UnicodeDecodeError:
            # Fallback to latin-1
            return txt_bytes.decode('latin-1').strip()
    
    def _extract_text_from_rtf(self, rtf_bytes: bytes) -> str:
        """Extract text from RTF file (basic extraction)."""
        try:
            # Decode RTF
            rtf_text = rtf_bytes.decode('utf-8', errors='ignore')
            
            # Remove RTF control sequences (basic cleanup)
            # Remove braces and control words
            text = re.sub(r'\\[a-z]+\d*\s?', '', rtf_text)
            text = re.sub(r'[{}]', '', text)
            text = re.sub(r'\\', '', text)
            
            # Clean up whitespace
            lines = [line.strip() for line in text.split('\n') if line.strip()]
            return '\n'.join(lines)
        except Exception as e:
            raise ValueError(f"Failed to parse RTF file: {str(e)}")
    
    def _extract_name(self, text: str) -> str:
        """Extract candidate name from resume text."""
        # Usually at the beginning, often in all caps or larger font
        lines = text.split('\n')[:10]  # Check first 10 lines
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Look for name patterns (2-4 words, mostly alphabetic)
            words = line.split()
            if 2 <= len(words) <= 4:
                # Check if it looks like a name (not too many numbers or special chars)
                alpha_chars = sum(c.isalpha() for c in line)
                if alpha_chars / len(line) > 0.8 and not any(keyword in line.lower() for keyword in ['email', 'phone', 'address', 'linkedin']):
                    return line
        
        return "Unknown"
    
    def _extract_email(self, text: str) -> Optional[str]:
        """Extract email address from text."""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text)
        return emails[0] if emails else None
    
    def _extract_phone(self, text: str) -> Optional[str]:
        """Extract phone number from text."""
        # Various phone number patterns
        patterns = [
            r'\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}',  # US format
            r'\+?[0-9]{1,3}[-.\s]?[0-9]{3,4}[-.\s]?[0-9]{3,4}[-.\s]?[0-9]{4}',  # International
            r'\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}'  # Simple format
        ]
        
        for pattern in patterns:
            phones = re.findall(pattern, text)
            if phones:
                return phones[0]
        
        return None
    
    def _extract_skills(self, text: str) -> List[str]:
        """Extract skills from resume text with refined boundary checks."""
        text_lower = text.lower()
        found_skills = []
        
        for skill in self.skill_keywords:
            skill_lower = skill.lower()
            if skill_lower in ['c++', 'c#']:
                pattern = r'\b' + re.escape(skill_lower) + r'(?:\b|[\s,;.]|$)'
            elif len(skill_lower) <= 3:
                pattern = r'\b' + re.escape(skill_lower) + r'\b'
            else:
                pattern = re.escape(skill_lower)
            if re.search(pattern, text_lower):
                found_skills.append(skill)
        
        # Also look for skills section
        skills_section = self._extract_section(text, ['skills', 'technical skills', 'competencies', 'technologies'])
        if skills_section:
            # Extract individual skills from the section
            skill_items = re.split(r'[,•\n\r|;]', skills_section)
            for item in skill_items:
                # Strip and clean leading/trailing symbols
                item = re.sub(r'^[^a-zA-Z0-9+#]+|[^a-zA-Z0-9+#]+$', '', item).strip()
                if 2 <= len(item) <= 30 and item.lower() not in [s.lower() for s in found_skills]:
                    # Make sure it's not a general heading keyword
                    if item.lower() not in ['skills', 'technical', 'tools', 'languages', 'technologies']:
                        found_skills.append(item)
        
        return list(set(found_skills))[:20]  # Limit to top 20 skills
    
    def _extract_section(self, text: str, section_headers: List[str]) -> Optional[str]:
        """Extract text from a specific section of the resume."""
        text_lower = text.lower()
        
        for header in section_headers:
            header_lower = header.lower()
            if header_lower in text_lower:
                # Find the section
                start_idx = text_lower.find(header_lower)
                if start_idx != -1:
                    # Get text after the header
                    section_text = text[start_idx:start_idx + 1000]
                    # Find next section or end
                    end_markers = ['\n\n', 'experience', 'education', 'projects', 'certifications']
                    for marker in end_markers:
                        if marker in section_text[len(header):].lower():
                            end_idx = section_text.lower().find(marker, len(header))
                            if end_idx != -1:
                                return section_text[len(header):end_idx]
                    return section_text[len(header):]
        
        return None
    
    def _extract_experience_years(self, text: str) -> float:
        """Extract years of experience from resume."""
        # Look for patterns like "5 years", "5+ years", "5-7 years"
        patterns = [
            r'(\d+)\+?\s*years?\s*(?:of\s*)?experience',
            r'(\d+)\+?\s*years?\s*(?:in|with)',
            r'experience\s*:?\s*(\d+)\+?\s*years?',
            r'(\d+)\+?\s*yrs?\s*(?:of\s*)?experience'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text.lower())
            if matches:
                # Return the maximum years found
                years = max(int(m) for m in matches)
                return min(years, 50)  # Cap at 50 years
        
        # Try to calculate from date ranges
        date_pattern = r'(20[0-9]{2})\s*[-–]\s*(present|20[0-9]{2})'
        dates = re.findall(date_pattern, text.lower())
        if dates:
            current_year = 2024
            total_years = 0
            for start, end in dates:
                start_year = int(start)
                end_year = current_year if end == 'present' else int(end)
                total_years += end_year - start_year
            return min(total_years, 50)
        
        return 0.0
    
    def _extract_education(self, text: str) -> List[str]:
        """Extract education information."""
        education = []
        text_lower = text.lower()
        
        # Look for education section
        edu_section = self._extract_section(text, ['education', 'academic', 'qualifications'])
        
        if edu_section:
            # Extract degree information
            for keyword in self.education_keywords:
                if keyword in text_lower:
                    # Find the context around the keyword
                    idx = text_lower.find(keyword)
                    context = text[max(0, idx-50):idx+100]
                    education.append(context.strip())
        
        return education[:3] if education else ["Not Specified"]
    
    def _extract_current_role(self, text: str, skills: List[str] = None, summary: str = "") -> str:
        """Extract current job title/role utilizing heuristics and skill mappings."""
        skills_lower = [s.lower() for s in (skills or [])]
        
        # Skill-to-role mappings
        if any(sk in skills_lower for sk in ['tensorflow', 'pytorch', 'keras', 'machine learning', 'deep learning', 'nlp', 'computer vision']):
            return "AI/ML Engineer"
        if any(sk in skills_lower for sk in ['aws', 'docker', 'kubernetes', 'devops', 'ansible', 'terraform', 'jenkins']):
            return "DevOps Engineer"
        if any(sk in skills_lower for sk in ['react', 'angular', 'vue', 'frontend', 'html', 'css', 'sass', 'typescript']):
            return "Frontend Developer"
        if any(sk in skills_lower for sk in ['node.js', 'node', 'express', 'backend']):
            return "Backend Developer"
        if any(sk in skills_lower for sk in ['python', 'django', 'flask']):
            return "Python Developer"
        if any(sk in skills_lower for sk in ['java', 'spring', 'spring boot']):
            return "Java Developer"
            
        # Fallback 1: Scan first 20 lines for specific job title markers
        lines = text.split('\n')[:20]
        role_indicators = ['engineer', 'developer', 'manager', 'analyst', 'designer', 'consultant',
                           'specialist', 'coordinator', 'director', 'lead', 'architect', 'scientist']
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if any(indicator in line.lower() for indicator in role_indicators):
                if not any(header in line.lower() for header in ['summary', 'objective', 'profile', 'contact', 'education', 'skills']):
                    if len(line) < 50:
                        return line.title()
                        
        # Fallback 2: Check summary text for roles
        if summary:
            summary_lower = summary.lower()
            for indicator in role_indicators:
                match = re.search(r'\b[a-zA-Z\s\-]{2,30}\s+' + indicator + r'\b', summary_lower)
                if match:
                    return match.group(0).strip().title()
                    
        return "Software Engineer"  # Safe default role fallback
    
    def _extract_company(self, text: str) -> str:
        """Extract current company name."""
        # Look for company indicators
        patterns = [
            r'(?:at|@)\s+([A-Z][A-Za-z\s&]+?)(?:\s*[-–,|]|\s*$)',
            r'([A-Z][A-Za-z\s&]+?)\s*[-–]\s*(?:engineer|developer|manager|analyst)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text)
            if matches:
                company = matches[0].strip()
                if len(company) > 2 and len(company) < 50:
                    return company
        
        return "Not Specified"
    
    def _extract_location(self, text: str) -> str:
        """Extract location from resume."""
        # Look for location patterns
        patterns = [
            r'([A-Z][a-z]+,\s*[A-Z]{2})',  # City, State
            r'([A-Z][a-z]+,\s*[A-Z][a-z]+)',  # City, Country
            r'Location\s*:?\s*([^\n]+)',
            r'Address\s*:?\s*([^\n]+)'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text)
            if matches:
                return matches[0].strip()
        
        return "Not Specified"
    
    def _extract_summary(self, text: str) -> str:
        """Extract professional summary."""
        # Look for summary/objective section
        summary_section = self._extract_section(text, ['summary', 'objective', 'profile', 'about'])
        
        if summary_section:
            # Clean and limit length
            summary = ' '.join(summary_section.split()[:50])
            return summary
        
        # Fallback: use first 100 words
        words = text.split()[:100]
        return ' '.join(words)


class ResumeRanker:
    """AI-powered resume ranking system with semantic search."""
    
    def __init__(self):
        self.parser = ResumeParser()
        self.semantic_engine = None
        
        # Initialize semantic engine if available
        if SEMANTIC_AVAILABLE:
            try:
                self.semantic_engine = SemanticEngine()
            except Exception:
                self.semantic_engine = None
    
    def rank_resumes(self, jd_text: str, resumes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Rank resumes against job description using semantic search.
        
        Args:
            jd_text: Job description text
            resumes: List of parsed resume dictionaries
                
        Returns:
            List of ranked candidates with scores
        """
        # Extract JD requirements
        jd_skills = self._extract_jd_skills(jd_text)
        jd_experience = self._extract_jd_experience(jd_text)
        jd_education = self._extract_jd_education(jd_text)
        
        # Debugging Output - JD Skills
        print(f"\n[DEBUG] Extracted JD skills: {jd_skills}")
        
        ranked_candidates = []
        
        # Use semantic scoring if available
        if self.semantic_engine:
            ranked_candidates = self._rank_with_semantic_search(jd_text, jd_skills, jd_experience, jd_education, resumes)
        else:
            # Fallback to keyword-based scoring
            ranked_candidates = self._rank_with_keywords(jd_text, jd_skills, jd_experience, jd_education, resumes)
        
        # Sort by final score descending
        ranked_candidates.sort(key=lambda x: x['final_score'], reverse=True)
        
        # Add ranks
        for idx, candidate in enumerate(ranked_candidates, 1):
            candidate['rank'] = idx
        
        return ranked_candidates
    
    def _rank_with_semantic_search(self, jd_text: str, jd_skills: List[str], 
                                   jd_experience: Dict[str, Any], jd_education: List[str],
                                   resumes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Rank resumes using semantic search (embeddings)."""
        try:
            # Prepare JD embedding
            jd_embedding = self.semantic_engine.encode_single(jd_text)
            
            # Prepare resume texts and embeddings
            resume_texts = [resume.get('raw_text', '') for resume in resumes]
            resume_embeddings = self.semantic_engine.encode(resume_texts, show_progress=False, use_cache=True)
            
            # Calculate semantic similarity scores
            from src.utils import batch_cosine_similarity
            semantic_scores = batch_cosine_similarity(resume_embeddings, jd_embedding)
            
            ranked_candidates = []
            for idx, resume in enumerate(resumes):
                # Get semantic score (0-100)
                semantic_score = min(max(float(semantic_scores[idx]) * 100, 0), 100)
                
                # Calculate component scores
                skills_score = self._calculate_skills_match_semantic(resume.get('skills', []), jd_skills, resume.get('raw_text', ''), jd_text)
                experience_score = self._calculate_experience_match(resume.get('experience_years', 0), jd_experience)
                education_score = self._calculate_education_match(resume.get('education', []), jd_education)
                
                # Calculate final score with semantic weighting
                final_score = (
                    skills_score * 0.40 +         # Skills match (40%)
                    experience_score * 0.30 +     # Experience match (30%)
                    education_score * 0.10 +      # Education match (10%)
                    semantic_score * 0.20         # Keyword/Semantic relevance (20%)
                )
                
                # Debugging Output - Candidate Skills, Component Scores, and Final Score
                print(f"[DEBUG] Candidate: {resume.get('name', 'Unknown')} ({resume.get('filename')})")
                print(f"  Extracted skills: {resume.get('skills', [])}")
                print(f"  Score components: Skills={skills_score:.1f}, Exp={experience_score:.1f}, Edu={education_score:.1f}, Semantic={semantic_score:.1f}")
                print(f"  Final score: {final_score:.1f}")
                
                # Generate insights
                strengths = self._identify_strengths_semantic(resume, jd_skills, jd_experience, semantic_score)
                missing_skills = self._identify_missing_skills(resume.get('skills', []), jd_skills)
                recommendation = self._generate_recommendation(final_score, strengths, missing_skills)
                
                ranked_candidates.append({
                    "candidate_id": resume.get('filename', 'Unknown'),
                    "name": resume.get('name', 'Unknown'),
                    "email": resume.get('email'),
                    "phone": resume.get('phone'),
                    "current_role": resume.get('current_role', 'Not Specified'),
                    "current_company": resume.get('current_company', 'Not Specified'),
                    "location": resume.get('location', 'Not Specified'),
                    "experience_years": resume.get('experience_years', 0),
                    "skills": resume.get('skills', []),
                    "education": resume.get('education', []),
                    "summary": resume.get('summary', ''),
                    "semantic_score": round(semantic_score, 1),
                    "skills_score": round(skills_score, 1),
                    "experience_score": round(experience_score, 1),
                    "education_score": round(education_score, 1),
                    "final_score": round(final_score, 1),
                    "strengths": strengths,
                    "missing_skills": missing_skills,
                    "recommendation": recommendation,
                    "raw_text": resume.get('raw_text', ''),
                })
            
            return ranked_candidates
            
        except Exception as e:
            # Fallback to keyword-based if semantic fails
            return self._rank_with_keywords(jd_text, jd_skills, jd_experience, jd_education, resumes)
    
    def _rank_with_keywords(self, jd_text: str, jd_skills: List[str], 
                           jd_experience: Dict[str, Any], jd_education: List[str],
                           resumes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Rank resumes using keyword matching (fallback method)."""
        ranked_candidates = []
        
        for resume in resumes:
            # Calculate component scores
            skills_score = self._calculate_skills_match(resume.get('skills', []), jd_skills)
            experience_score = self._calculate_experience_match(resume.get('experience_years', 0), jd_experience)
            education_score = self._calculate_education_match(resume.get('education', []), jd_education)
            keyword_score = self._calculate_keyword_match(resume.get('raw_text', ''), jd_text)
            
            # Calculate final score (weighted)
            final_score = (
                skills_score * 0.40 +         # Skills match (40%)
                experience_score * 0.30 +     # Experience match (30%)
                education_score * 0.10 +      # Education match (10%)
                keyword_score * 0.20          # Keyword relevance (20%)
            )
            
            # Debugging Output - Candidate Skills, Component Scores, and Final Score (Fallback)
            print(f"[DEBUG] Candidate (Keyword): {resume.get('name', 'Unknown')} ({resume.get('filename')})")
            print(f"  Extracted skills: {resume.get('skills', [])}")
            print(f"  Score components: Skills={skills_score:.1f}, Exp={experience_score:.1f}, Edu={education_score:.1f}, Keyword={keyword_score:.1f}")
            print(f"  Final score: {final_score:.1f}")
            
            # Generate insights
            strengths = self._identify_strengths(resume, jd_skills, jd_experience)
            missing_skills = self._identify_missing_skills(resume.get('skills', []), jd_skills)
            recommendation = self._generate_recommendation(final_score, strengths, missing_skills)
            
            ranked_candidates.append({
                "candidate_id": resume.get('filename', 'Unknown'),
                "name": resume.get('name', 'Unknown'),
                "email": resume.get('email'),
                "phone": resume.get('phone'),
                "current_role": resume.get('current_role', 'Not Specified'),
                "current_company": resume.get('current_company', 'Not Specified'),
                "location": resume.get('location', 'Not Specified'),
                "experience_years": resume.get('experience_years', 0),
                "skills": resume.get('skills', []),
                "education": resume.get('education', []),
                "summary": resume.get('summary', ''),
                "keyword_score": round(keyword_score, 1),
                "skills_score": round(skills_score, 1),
                "experience_score": round(experience_score, 1),
                "education_score": round(education_score, 1),
                "final_score": round(final_score, 1),
                "strengths": strengths,
                "missing_skills": missing_skills,
                "recommendation": recommendation,
                "raw_text": resume.get('raw_text', ''),
            })
        
        return ranked_candidates
    
    def _calculate_skills_match_semantic(self, candidate_skills: List[str], jd_skills: List[str], 
                                         resume_text: str, jd_text: str) -> float:
        """Calculate skills match score using semantic similarity (0-100)."""
        if not jd_skills:
            return 50.0
        
        # Use semantic similarity between resume and JD
        if self.semantic_engine:
            try:
                # Create skill-focused text
                resume_skills_text = " ".join(candidate_skills) + " " + resume_text[:500]
                jd_skills_text = " ".join(jd_skills) + " " + jd_text[:500]
                
                resume_emb = self.semantic_engine.encode_single(resume_skills_text)
                jd_emb = self.semantic_engine.encode_single(jd_skills_text)
                
                from src.utils import cosine_similarity
                similarity = cosine_similarity(resume_emb.reshape(1, -1), jd_emb.reshape(1, -1))[0][0]
                return min(max(similarity * 100, 0), 100)
            except Exception:
                pass
        
        # Fallback to keyword matching
        return self._calculate_skills_match(candidate_skills, jd_skills)
    
    def _extract_jd_skills(self, jd_text: str) -> List[str]:
        """Extract required skills from job description with refined boundary checks."""
        text_lower = jd_text.lower()
        found_skills = []
        
        for skill in self.parser.skill_keywords:
            skill_lower = skill.lower()
            if skill_lower in ['c++', 'c#']:
                pattern = r'\b' + re.escape(skill_lower) + r'(?:\b|[\s,;.]|$)'
            elif len(skill_lower) <= 3:
                pattern = r'\b' + re.escape(skill_lower) + r'\b'
            else:
                pattern = re.escape(skill_lower)
            if re.search(pattern, text_lower):
                found_skills.append(skill)
        
        # Also look for skills section
        skills_section = self.parser._extract_section(jd_text, ['skills', 'requirements', 'qualifications', 'technical skills'])
        if skills_section:
            skill_items = re.split(r'[,•\n\r|;]', skills_section)
            for item in skill_items:
                item = re.sub(r'^[^a-zA-Z0-9+#]+|[^a-zA-Z0-9+#]+$', '', item).strip()
                if 2 <= len(item) <= 30 and item.lower() not in [s.lower() for s in found_skills]:
                    if item.lower() not in ['skills', 'technical', 'tools', 'languages', 'technologies']:
                        found_skills.append(item)
        
        return list(set(found_skills))
    
    def _extract_jd_experience(self, jd_text: str) -> Dict[str, Any]:
        """Extract experience requirements from JD."""
        experience = {"min_years": 0, "max_years": 10, "preferred_years": 5}
        
        # Look for experience patterns
        patterns = [
            r'(\d+)\+?\s*[-–to]+\s*(\d+)\+?\s*years?\s*(?:of\s*)?experience',
            r'(\d+)\+?\s*years?\s*(?:of\s*)?experience',
            r'minimum\s*(\d+)\s*years?',
            r'at least\s*(\d+)\s*years?'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, jd_text.lower())
            if matches:
                if isinstance(matches[0], tuple):
                    experience["min_years"] = int(matches[0][0])
                    experience["max_years"] = int(matches[0][1]) if len(matches[0]) > 1 else 10
                else:
                    experience["min_years"] = int(matches[0])
                break
        
        return experience
    
    def _extract_jd_education(self, jd_text: str) -> List[str]:
        """Extract education requirements from JD."""
        education = []
        text_lower = jd_text.lower()
        
        for keyword in self.parser.education_keywords:
            if keyword in text_lower:
                education.append(keyword)
        
        return education

    def _extract_jd_responsibilities(self, jd_text: str) -> List[str]:
        """Extract key responsibilities/duties from JD."""
        responsibilities = []
        # Find sections like "responsibilities", "what you will do", "duties", "role"
        section = self.parser._extract_section(jd_text, ['responsibilities', 'what you will do', 'duties', 'role', 'key responsibilities'])
        if section:
            items = re.split(r'[,•\n\r]', section)
            for item in items:
                item = item.strip()
                if 10 <= len(item) <= 150:
                    responsibilities.append(item)
        
        # Fallback if none found
        if not responsibilities:
            lines = jd_text.split('\n')
            for line in lines:
                line = line.strip()
                if line.startswith(('-', '*', '•')) or any(line.lower().startswith(verb) for verb in ['manage', 'develop', 'lead', 'build', 'create', 'design', 'support']):
                    clean_line = line.lstrip('-*• ').strip()
                    if 10 <= len(clean_line) <= 150:
                        responsibilities.append(clean_line)
                        if len(responsibilities) >= 5:
                            break
                            
        return responsibilities[:5] if responsibilities else ["Not Specified"]
    
    def _calculate_skills_match(self, candidate_skills: List[str], jd_skills: List[str]) -> float:
        """Calculate skills match score (0-100)."""
        if not jd_skills:
            return 50.0
        
        candidate_skills_lower = [s.lower() for s in candidate_skills]
        jd_skills_lower = [s.lower() for s in jd_skills]
        
        matched = sum(1 for skill in jd_skills_lower if any(skill in cs or cs in skill for cs in candidate_skills_lower))
        
        match_percentage = (matched / len(jd_skills)) * 100
        return min(match_percentage, 100.0)
    
    def _calculate_experience_match(self, candidate_years: float, jd_requirements: Dict[str, Any]) -> float:
        """Calculate experience match score (0-100)."""
        min_years = jd_requirements.get('min_years', 0)
        max_years = jd_requirements.get('max_years', 10)
        preferred = jd_requirements.get('preferred_years', 5)
        
        if candidate_years >= min_years:
            # Full marks if meets minimum
            score = 100.0
            
            # Bonus for exceeding preferred
            if candidate_years > preferred:
                # Diminishing returns for excessive experience
                excess = candidate_years - preferred
                bonus = min(excess * 2, 10)  # Max 10 point bonus
                score = min(score + bonus, 100.0)
            
            # Penalty for being overqualified (too much experience)
            if candidate_years > max_years + 5:
                score -= 10
        else:
            # Partial score if below minimum
            if min_years > 0:
                score = (candidate_years / min_years) * 100
            else:
                score = 50.0
        
        return max(0.0, min(score, 100.0))
    
    def _calculate_education_match(self, candidate_education: List[str], jd_education: List[str]) -> float:
        """Calculate education match score (0-100)."""
        if not jd_education:
            return 70.0  # Default good score if no specific requirement
        
        if not candidate_education or candidate_education == ["Not Specified"]:
            return 30.0
        
        candidate_edu_lower = ' '.join(candidate_education).lower()
        
        # Education level hierarchy
        edu_levels = {
            'phd': 5, 'doctorate': 5,
            'master': 4, 'mba': 4, 'm.tech': 4, 'm.sc': 4, 'm.e': 4, 'mca': 4,
            'bachelor': 3, 'b.tech': 3, 'b.sc': 3, 'b.e': 3, 'bca': 3,
            'diploma': 2, 'certification': 1
        }
        
        # Find highest candidate education level
        candidate_level = 0
        for edu, level in edu_levels.items():
            if edu in candidate_edu_lower:
                candidate_level = max(candidate_level, level)
        
        # Find required education level
        required_level = 0
        for edu, level in edu_levels.items():
            if any(edu in req.lower() for req in jd_education):
                required_level = max(required_level, level)
        
        if required_level == 0:
            return 70.0
        
        if candidate_level >= required_level:
            return 100.0
        elif candidate_level == required_level - 1:
            return 70.0
        else:
            return 40.0
    
    def _calculate_keyword_match(self, resume_text: str, jd_text: str) -> float:
        """Calculate keyword relevance score using semantic similarity (0-100)."""
        if not jd_text or not resume_text:
            return 50.0
        
        # Use semantic similarity if available
        if self.semantic_engine:
            try:
                resume_emb = self.semantic_engine.encode_single(resume_text[:1000])
                jd_emb = self.semantic_engine.encode_single(jd_text[:1000])
                
                from src.utils import cosine_similarity
                similarity = cosine_similarity(resume_emb.reshape(1, -1), jd_emb.reshape(1, -1))[0][0]
                return min(max(similarity * 100, 0), 100)
            except Exception:
                pass
        
        # Fallback to simple keyword matching
        text_lower = resume_text.lower()
        jd_words = set(re.findall(r'\b[a-zA-Z]{4,}\b', jd_text.lower()))
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
        jd_keywords = jd_words - stop_words
        
        if not jd_keywords:
            return 50.0
        
        matched = sum(1 for keyword in jd_keywords if keyword in text_lower)
        match_percentage = (matched / len(jd_keywords)) * 100
        return min(match_percentage, 100.0)
    
    def _identify_strengths(self, resume: Dict[str, Any], jd_skills: List[str], 
                           jd_experience: Dict[str, Any]) -> List[str]:
        """Identify candidate strengths relative to JD."""
        strengths = []
        
        # Skills strength
        skills_score = self._calculate_skills_match(resume.get('skills', []), jd_skills)
        if skills_score >= 80:
            strengths.append(f"Excellent skill match ({skills_score:.0f}%)")
        elif skills_score >= 60:
            strengths.append(f"Good skill coverage ({skills_score:.0f}%)")
        
        # Experience strength
        exp_years = resume.get('experience_years', 0)
        min_years = jd_experience.get('min_years', 0)
        if exp_years >= min_years + 3:
            strengths.append(f"Exceeds experience requirement ({exp_years} years)")
        elif exp_years >= min_years:
            strengths.append(f"Meets experience requirement ({exp_years} years)")
        
        # Education strength
        if resume.get('education') and resume['education'] != ["Not Specified"]:
            strengths.append("Has relevant education background")
        
        # Skills diversity
        if len(resume.get('skills', [])) >= 10:
            strengths.append("Diverse skill set")
        
        return strengths[:5]  # Limit to top 5
    
    def _identify_strengths_semantic(self, resume: Dict[str, Any], jd_skills: List[str], 
                                    jd_experience: Dict[str, Any], semantic_score: float) -> List[str]:
        """Identify candidate strengths using semantic scores."""
        strengths = []
        
        # Semantic match strength
        if semantic_score >= 85:
            strengths.append("Outstanding semantic match with job requirements")
        elif semantic_score >= 70:
            strengths.append("Excellent overall profile alignment with JD")
        elif semantic_score >= 60:
            strengths.append("Good overall profile alignment")
        
        # Skills match - detailed analysis
        resume_skills = [s.lower() for s in resume.get('skills', [])]
        matched_skills = [s for s in jd_skills if s.lower() in resume_skills]
        match_percentage = (len(matched_skills) / len(jd_skills) * 100) if jd_skills else 0
        
        if match_percentage >= 90:
            strengths.append(f"Exceptional skills match ({len(matched_skills)}/{len(jd_skills)} required skills - {match_percentage:.0f}%)")
        elif match_percentage >= 70:
            strengths.append(f"Strong technical skills coverage ({len(matched_skills)}/{len(jd_skills)} required skills)")
        elif match_percentage >= 50:
            strengths.append(f"Moderate skills alignment ({len(matched_skills)}/{len(jd_skills)} required skills)")
        
        # Highlight specific strong skills
        if matched_skills:
            top_skills = matched_skills[:3]
            strengths.append(f"Key strengths: {', '.join(top_skills).title()}")
        
        # Experience strength
        exp_years = resume.get('experience_years', 0)
        if jd_experience:
            min_years = jd_experience.get('min_years', 0)
            max_years = jd_experience.get('max_years', 10)
            
            if exp_years >= min_years and exp_years <= max_years:
                strengths.append(f"Ideal experience level ({exp_years} years - within required range)")
            elif exp_years > max_years:
                strengths.append(f"Senior-level experience ({exp_years} years - exceeds requirement)")
            elif exp_years >= min_years:
                strengths.append(f"Meets minimum experience requirement ({exp_years} years)")
        
        # Education strength
        education = resume.get('education', [])
        if education and education[0] != "Not Specified":
            strengths.append("Has relevant educational background")
        
        # Location strength
        location = resume.get('location', '')
        if location and location != "Not Specified":
            strengths.append(f"Located in {location}")
        
        return strengths[:5] if strengths else ["Profile shows potential"]
    
    def _identify_missing_skills(self, candidate_skills: List[str], jd_skills: List[str]) -> List[str]:
        """Identify skills missing from candidate profile."""
        candidate_skills_lower = [s.lower() for s in candidate_skills]
        
        missing = []
        for skill in jd_skills:
            skill_lower = skill.lower()
            if not any(skill_lower in cs or cs in skill_lower for cs in candidate_skills_lower):
                if len(missing) < 10:  # Limit to top 10
                    missing.append(skill)
        
        return missing
    
    def _generate_recommendation(self, score: float, strengths: List[str], missing_skills: List[str]) -> str:
        """Generate AI recommendation based on score with four-tier system."""
        if score >= 85:
            return "Highly Recommended"
        elif score >= 70:
            return "Recommended"
        elif score >= 55:
            return "Consider"
        else:
            return "Not Suitable"


# Utility functions for file handling
def validate_file(file) -> tuple[bool, str]:
    """
    Validate uploaded file.
    Supports: PDF, DOCX, TXT, RTF, and other text-based formats.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if file is None:
        return False, "No file uploaded"
    
    # Check file size (12 MB limit)
    max_size = 12 * 1024 * 1024  # 12 MB in bytes
    if hasattr(file, 'size') and file.size > max_size:
        return False, f"File size exceeds 12 MB limit (current: {file.size / (1024*1024):.1f} MB)"
    
    # Check file type - accept common formats
    if hasattr(file, 'name'):
        file_ext = Path(file.name).suffix.lower()
        supported_formats = ['.pdf', '.docx', '.doc', '.txt', '.rtf', '.text']
        
        if file_ext not in supported_formats:
            return False, f"Unsupported format. Supported: PDF, DOCX, TXT, RTF"
    
    return True, ""


def get_file_size_mb(file) -> float:
    """Get file size in MB."""
    if hasattr(file, 'size'):
        return file.size / (1024 * 1024)
    return 0.0