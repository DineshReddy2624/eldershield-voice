export const SUPPORTED_LANGUAGES = [
  {
    code: 'te',
    name: 'Telugu',
    nativeName: 'తెలుగు',
    welcomeTitle: 'ఎల్డర్‌షీల్డ్ వాయిస్‌కు స్వాగతం',
    welcomeSubtitle:
      'ఒంటరిగా నివసించే పెద్దవారి కోసం సులభమైన, బహుభాషా వాయిస్ భద్రతా సహాయం.',
    elderTab: 'పెద్దవారి హోమ్',
    familyTab: 'కుటుంబ డ్యాష్‌బోర్డ్',
    elderGreeting: 'నమస్కారం! మీరు సురక్షితంగా ఉన్నారా?',
    sosPreviewLabel: 'వాయిస్ SOS (రాబోయే ఫీచర్)',
    checkInPreviewLabel: 'రోజువారీ భద్రతా చెక్-ఇన్ (రాబోయే ఫీచర్)',
    medicinePreviewLabel: 'మందుల రిమైండర్లు (రాబోయే ఫీచర్)',
  },
  {
    code: 'hi',
    name: 'Hindi',
    nativeName: 'हिन्दी',
    welcomeTitle: 'एल्डरशील्ड वॉइस में आपका स्वागत है',
    welcomeSubtitle:
      'अकेले रहने वाले वरिष्ठ नागरिकों के लिए सरल, बहुभाषी वॉइस सुरक्षा और परिवार सहायता।',
    elderTab: 'वरिष्ठ होम',
    familyTab: 'परिवार डैशबोर्ड',
    elderGreeting: 'नमस्ते! क्या आप सुरक्षित हैं?',
    sosPreviewLabel: 'वॉइस SOS (आगामी सुविधा)',
    checkInPreviewLabel: 'दैनिक सुरक्षा चेक-इन (आगामी सुविधा)',
    medicinePreviewLabel: 'दवा रिमाइंडर (आगामी सुविधा)',
  },
  {
    code: 'ta',
    name: 'Tamil',
    nativeName: 'தமிழ்',
    welcomeTitle: 'எல்டர்ஷீல்ட் வாய்ஸிற்கு வரவேற்கிறோம்',
    welcomeSubtitle:
      'தனியாக வாழும் மூத்த குடிமக்களுக்கான எளிய பன்மொழி குரல் பாதுகாப்பு மற்றும் குடும்ப உதவி.',
    elderTab: 'மூத்தோர் முகப்பு',
    familyTab: 'குடும்ப டாஷ்போர்டு',
    elderGreeting: 'வணக்கம்! நீங்கள் பாதுகாப்பாக இருக்கிறீர்களா?',
    sosPreviewLabel: 'குரல் SOS (வரவிருக்கும் அம்சம்)',
    checkInPreviewLabel: 'தினசரி பாதுகாப்பு சரிபார்ப்பு (வரவிருக்கும் அம்சம்)',
    medicinePreviewLabel: 'மருந்து நினைவூட்டல்கள் (வரவிருக்கும் அம்சம்)',
  },
  {
    code: 'en',
    name: 'English',
    nativeName: 'English',
    welcomeTitle: 'Welcome to ElderShield Voice',
    welcomeSubtitle:
      'Simple, multilingual voice-first safety and family assistance for seniors living independently.',
    elderTab: 'Elder Home',
    familyTab: 'Family Dashboard',
    elderGreeting: 'Hello! Everything is ready for your voice assistance.',
    sosPreviewLabel: 'Voice SOS (Planned Feature)',
    checkInPreviewLabel: 'Daily Safety Check-in (Planned Feature)',
    medicinePreviewLabel: 'Medicine Reminders (Planned Feature)',
  },
];

export function getLanguageConfig(code) {
  return (
    SUPPORTED_LANGUAGES.find((lang) => lang.code === code) ||
    SUPPORTED_LANGUAGES.find((lang) => lang.code === 'en')
  );
}
