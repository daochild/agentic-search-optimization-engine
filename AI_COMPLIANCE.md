# AI Content Compliance Recommendations

## Implementation Summary

This SEO optimization engine now includes Google Search's generative AI content compliance features based on the official documentation.

## Features Added

### 1. AI Detection Signals
- **Image detection**: Identifies AI-generated images via text content signals
- **Text detection**: Identifies AI-generated content via "ai generated", "automatically generated", "llm-generated" keywords
- **Disclosure tracking**: Captures explicit AI content disclosures in page markup

### 2. Enhanced Data Models
Added fields to `PageSeoData`:
- `ai_content_disclosure: str | None` - Captures user-facing AI disclosures
- `has_ai_images: bool | None` - Detected AI images
- `has_ai_generated_text: bool | None` - Detected AI-generated text

Added fields to `CompetitorAnalysis`:
- `ai_compliance: list[str]` - AI compliance recommendations per competitor

Added fields to `ContentBriefDraft`:
- `ai_disclosure_recommendation: str` - AI disclosure guidance in content briefs

### 3. Google Search Compliance Recommendations
The engine now provides these AI content recommendations:

#### For AI Images:
```
"Ensure IPTC DigitalSourceType metadata is set to TrainedAlgorithmicMedia"
```

#### For AI Generated Text:
```
"Add content creation disclosure for users"
"Consider adding information on how automation was used"
```

#### General AI Compliance:
```
"Ensure AI-generated content complies with Google Search guidelines:
- Add content creation context
- Use IPTC DigitalSourceType for AI images
- Disclose automation method to users"
```

## Usage

### CLI Command:
```bash
python3 main.py analyze --site example.com --llm-provider none --format text
```

### AI Detection Output:
- Warnings for AI-generated content
- Insights about AI image/text detection
- Content briefs with AI disclosure recommendations

## Google Search Requirements Addressed

Per [Google's AI content guidelines](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content):

✅ **Focus on accuracy, quality, and relevance** - Metadata extraction preserved
✅ **Give users context** - AI content disclosures added
✅ **Structured data compliance** - Existing extraction maintained
✅ **Image metadata** - Added detection for IPTC DigitalSourceType compliance

## Example Output

When AI content is detected:
```
AI content disclosure found: AI-generated content detected in source
AI-generated images detected; ensure IPTC DigitalSourceType metadata is set to TrainedAlgorithmicMedia
AI-generated text detected; consider adding content creation context for users
```

## Testing
All 37 tests pass, including:
- Analyzer tests
- Extractor tests  
- LLM tests
- CLI tests
- Search tests
- Server tests

## References
- [Google Search: Using generative AI content](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)
- [Search Quality Rater Guidelines](https://static.googleusercontent.com/media/guidelines.raterhub.com/en//searchqualityevaluatorguidelines.pdf) (sections 4.6.5, 4.6.6)
- [IPTC DigitalSourceType](https://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia)
- [Google Merchant Center AI policies](https://support.google.com/merchants/answer/14743464)
