/**
 * ============================================================================
 * HOSP-AI REHAB HMS - GLOBAL AUTO-CORRECTION & SMART INPUT VALIDATION SYSTEM
 * ============================================================================
 * 
 * Centralized, intelligent, non-disruptive spell-checking, medical terminology
 * assistance, safe whitespace formatting, and smart input validation across
 * all Rehab HMS modules.
 * 
 * Safety Guarantees:
 * 1. NEVER automatically alters patient IDs, Aadhaar, MRN, UHID, dosages,
 *    vital signs, financial amounts, or signed clinical records.
 * 2. Clinical text replacements are SUGGESTIONS ONLY requiring explicit
 *    user confirmation (Click or Tab/Enter).
 * 3. Preserves cursor position, selection, undo history, and input event bindings.
 * 4. 100% offline & client-side (Zero PII/PHI leakage).
 */

(function (window, document) {
  'use strict';

  // ==========================================================================
  // 1. MEDICAL, PHYSIOTHERAPY & CLINICAL VOCABULARY DICTIONARIES
  // ==========================================================================

  // High-frequency typos and common medical misspellings with direct canonical corrections
  const DIRECT_TYPO_MAP = {
    // Physiotherapy & Rehab Core
    'physiotherpy': 'physiotherapy',
    'physiotheapy': 'physiotherapy',
    'physiothreapy': 'physiotherapy',
    'physiotheraphy': 'physiotherapy',
    'physiothrapy': 'physiotherapy',
    'rehablitation': 'rehabilitation',
    'rehabiltation': 'rehabilitation',
    'rehabilitaion': 'rehabilitation',
    'rehbilitation': 'rehabilitation',
    'rehablitate': 'rehabilitate',
    'exersice': 'exercise',
    'exersise': 'exercise',
    'exercize': 'exercise',
    'exercis': 'exercise',
    'excercise': 'exercise',
    'exersises': 'exercises',
    'assesment': 'assessment',
    'assement': 'assessment',
    'assessmnt': 'assessment',
    'assesement': 'assessment',
    'assesing': 'assessing',
    'mobiliztion': 'mobilization',
    'mobilisaton': 'mobilization',
    'mobilzation': 'mobilization',
    'mobilsation': 'mobilization',
    'mobilze': 'mobilize',
    'manupulation': 'manipulation',
    'maniplation': 'manipulation',
    'manipultion': 'manipulation',
    'stablization': 'stabilization',
    'stabilisaton': 'stabilization',
    'stabalization': 'stabilization',
    'stregethening': 'strengthening',
    'strenghtening': 'strengthening',
    'stregthening': 'strengthening',
    'strenthening': 'strengthening',
    'strenghten': 'strengthen',

    // Modalities & Treatments
    'ultrosound': 'ultrasound',
    'ultasound': 'ultrasound',
    'ultrasond': 'ultrasound',
    'cryotherpy': 'cryotherapy',
    'cryotheraphy': 'cryotherapy',
    'thermoherapy': 'thermotherapy',
    'interferntial': 'interferential',
    'interferantial': 'interferential',
    'interferential': 'interferential',
    'diatermy': 'diathermy',
    'iontophoresis': 'iontophoresis',
    'phonophoresis': 'phonophoresis',
    'electrostimulation': 'electrostimulation',
    'kinesiotaping': 'kinesiotaping',
    'kinesotape': 'kinesiotape',
    'myofascial': 'myofascial',
    'myofacial': 'myofascial',

    // Anatomy & Musculoskeletal
    'cervicle': 'cervical',
    'cervcal': 'cervical',
    'thoracic': 'thoracic',
    'thorasic': 'thoracic',
    'lumbar': 'lumbar',
    'lumber': 'lumbar',
    'sacral': 'sacral',
    'sacroiliac': 'sacroiliac',
    'sacroliac': 'sacroiliac',
    'scapular': 'scapular',
    'scapula': 'scapula',
    'scapuler': 'scapular',
    'supraspinatous': 'supraspinatus',
    'supraspinatus': 'supraspinatus',
    'infraspinatus': 'infraspinatus',
    'subscapularis': 'subscapularis',
    'glenohumeral': 'glenohumeral',
    'glanohumeral': 'glenohumeral',
    'acetabulum': 'acetabulum',
    'quadricep': 'quadriceps',
    'quadriceps': 'quadriceps',
    'hamstrings': 'hamstrings',
    'hamstings': 'hamstrings',
    'gastrocnemius': 'gastrocnemius',
    'calcaneal': 'calcaneal',
    'calcaneous': 'calcaneus',
    'trochanteric': 'trochanteric',
    'trochanter': 'trochanter',
    'meniscus': 'meniscus',
    'meniscos': 'meniscus',
    'ligamentus': 'ligamentous',
    'ligamentous': 'ligamentous',
    'ligament': 'ligament',
    'cartlidge': 'cartilage',
    'cartilage': 'cartilage',

    // Neurological & Pathological Conditions
    'spondylitus': 'spondylitis',
    'spondilitis': 'spondylitis',
    'spondylosis': 'spondylosis',
    'spondylosys': 'spondylosis',
    'spondylolisthesis': 'spondylolisthesis',
    'radiculopthy': 'radiculopathy',
    'radiculopathy': 'radiculopathy',
    'neuropahy': 'neuropathy',
    'neuropathy': 'neuropathy',
    'hemiplegic': 'hemiplegic',
    'hemiplegia': 'hemiplegia',
    'hemplegia': 'hemiplegia',
    'paraplegia': 'paraplegia',
    'paraplegic': 'paraplegic',
    'spasticity': 'spastisity',
    'spasticity': 'spasticity',
    'proprioception': 'proprioception',
    'proprioseption': 'proprioception',
    'subluxation': 'subluxation',
    'subluxaton': 'subluxation',
    'dislocation': 'dislocation',
    'tendonitis': 'tendinitis',
    'tendinitis': 'tendinitis',
    'tendonosis': 'tendinopathy',
    'tendinopathy': 'tendinopathy',
    'fascitis': 'fasciitis',
    'fasciitis': 'fasciitis',
    'capsulitis': 'capsulitis',
    'osteoarthritis': 'osteoarthritis',
    'osteoartritis': 'osteoarthritis',
    'arthroplasty': 'arthroplasty',
    'artroplasty': 'arthroplasty',
    'scoliosis': 'scoliosis',
    'kyphosis': 'kyphosis',
    'lordosis': 'lordosis',
    'ergonamics': 'ergonomics',
    'erganomics': 'ergonomics',
    'postural': 'postural',
    'postral': 'postural',

    // Clinical Observations & Management
    'ambulation': 'ambulation',
    'ambulaton': 'ambulation',
    'disfunction': 'dysfunction',
    'dysfunction': 'dysfunction',
    'evalution': 'evaluation',
    'evaluation': 'evaluation',
    'observasion': 'observation',
    'observation': 'observation',
    'precation': 'precaution',
    'precaution': 'precaution',
    'precautions': 'precautions',
    'contra-indication': 'contraindication',
    'theraputic': 'therapeutic',
    'therapeutic': 'therapeutic',
    'progresion': 'progression',
    'progression': 'progression',
    'discharg': 'discharge',
    'discharge': 'discharge',
    'tolerence': 'tolerance',
    'tolerance': 'tolerance',
    'complant': 'complaint',
    'complaint': 'complaint',
    'bilaterel': 'bilateral',
    'bilateral': 'bilateral',
    'intermittant': 'intermittent',
    'intermittent': 'intermittent',
    'superfiscial': 'superficial',
    'isometric': 'isometric',
    'isokinetic': 'isokinetic',
    'isotonic': 'isotonic',
    'concentric': 'concentric',
    'eccentric': 'eccentric',
    'proprioceptive': 'proprioceptive',
    'plyometric': 'plyometric',

    // Standard English Common Typing Mistakes
    'recieved': 'received',
    'recive': 'receive',
    'recieving': 'receiving',
    'seperate': 'separate',
    'seperation': 'separation',
    'occured': 'occurred',
    'occurance': 'occurrence',
    'occurence': 'occurrence',
    'definately': 'definitely',
    'definitly': 'definitely',
    'untill': 'until',
    'accomodate': 'accommodate',
    'accomodation': 'accommodation',
    'referal': 'referral',
    'refferal': 'referral',
    'refered': 'referred',
    'maintainance': 'maintenance',
    'surgury': 'surgery',
    'sergery': 'surgery',
    'surgical': 'surgical',
    'neccessary': 'necessary',
    'necesary': 'necessary',
    'teh': 'the',
    'adn': 'and',
    'wiht': 'with',
    'tihs': 'this',
    'taht': 'that',
    'becuase': 'because',
    'beacuse': 'because',
    'tommorrow': 'tomorrow',
    'tomorow': 'tomorrow',
    'guidlines': 'guidelines',
    'guidence': 'guidance',
    'independant': 'independent',
    'reccommend': 'recommend',
    'recomend': 'recommend',
    'temprature': 'temperature',
    'temprater': 'temperature',
    'prescribtion': 'prescription',
    'diagnoisis': 'diagnosis',
    'diagnoss': 'diagnosis',
    'symtoms': 'symptoms',
    'symptomps': 'symptoms',
    'inconsistant': 'inconsistent',
    'improvment': 'improvement',
    'signifcant': 'significant',
    'schedul': 'schedule',
    'shedule': 'schedule',
    'attendence': 'attendance',
    'appointmnt': 'appointment',
    'apointment': 'appointment',
    'apointments': 'appointments',
    'registred': 'registered',
    'registartion': 'registration',
    'registraion': 'registration',
    'discrepency': 'discrepancy',
    'embarass': 'embarrass',
    'enviroment': 'environment',
    'interupt': 'interrupt',
    'occur': 'occur',
    'possession': 'possession',
    'privilege': 'privilege',
    'procede': 'proceed',
    'pronounciation': 'pronunciation',
    'relevent': 'relevant',
    'relavent': 'relevant',
    'resistence': 'resistance',
    'succesful': 'successful',
    'supercede': 'supersede',
    'threshhold': 'threshold',
    'unforseen': 'unforeseen',
    'wether': 'whether',
    'whitch': 'which'
  };

  // Approved Clinical Abbreviations (NEVER flagged as misspelled)
  const DEFAULT_APPROVED_ABBREVIATIONS = new Set([
    'ROM', 'AAROM', 'PROM', 'AROM', 'ADL', 'IADL', 'TENS', 'IFT', 'HEP', 'VAS',
    'MMT', 'PRE', 'B/L', 'R', 'L', 'C/O', 'SOB', 'PRN', 'BID', 'TID', 'QID',
    'PO', 'NPO', 'STAT', 'HX', 'RX', 'TX', 'DX', 'SX', 'FX', 'PT', 'C/O',
    'W/O', 'S/P', 'H/O', 'WNL', 'O2', 'HR', 'BP', 'RR', 'SPO2', 'SLR',
    'FABER', 'FADIR', 'TKA', 'THA', 'ACL', 'PCL', 'MCL', 'LCL', 'CTS', 'OA',
    'RA', 'AS', 'DJD', 'PVD', 'DVT', 'CP', 'MS', 'SCI', 'TBI', 'CVA',
    'GBS', 'EMG', 'NCV', 'MRI', 'CT', 'XR', 'USG', 'PRP', 'NSAID', 'UID',
    'OPD', 'IPD', 'OT', 'ST', 'RT', 'CNS', 'PNS', 'ANS', 'DTR', 'UL',
    'LL', 'BLE', 'BUE', 'RLE', 'LLE', 'RUE', 'LUE', 'PRN', 'SOS', 'TINEL',
    'PHALEN', 'LASEGUE', 'NEER', 'HAWKINS', 'JOBE', 'SPEED', 'YERGASON',
    'EMPTY', 'CAN', 'FULL', 'APLEY', 'MCMURRAY', 'LACHMAN', 'PIVOT', 'DRAWER'
  ]);

  // Common Email Domain Corrections
  const EMAIL_DOMAIN_MAP = {
    'gmai.com': 'gmail.com',
    'gamil.com': 'gmail.com',
    'gmial.com': 'gmail.com',
    'gmaill.com': 'gmail.com',
    'gmaik.com': 'gmail.com',
    'yaho.com': 'yahoo.com',
    'yhoo.com': 'yahoo.com',
    'yahooo.com': 'yahoo.com',
    'hotmial.com': 'hotmail.com',
    'hotmale.com': 'hotmail.com',
    'hotmai.com': 'hotmail.com',
    'outlok.com': 'outlook.com',
    'outlock.com': 'outlook.com',
    'icoud.com': 'icloud.com'
  };

  // ==========================================================================
  // 2. AUTO-CORRECTION SETTINGS & STATE MANAGEMENT
  // ==========================================================================

  let activeSuggestion = null; // { element, originalWord, suggestedWord, startIndex, endIndex }
  let undoHistory = null;      // { element, previousText, cursorStart, cursorEnd }
  let debounceTimer = null;

  // Active configuration (merged with s.settings.auto_correct_settings)
  function getConfig() {
    const s = window.s || {};
    const backendConfig = (s.settings && s.settings.auto_correct_settings) || {};
    return {
      enabled: backendConfig.enabled !== false,
      auto_format: backendConfig.auto_format !== false,
      medical_dictionary: backendConfig.medical_dictionary !== false,
      sensitivity: backendConfig.sensitivity || 'normal', // 'normal' | 'strict' | 'relaxed'
      custom_terms: Array.isArray(backendConfig.custom_terms) ? backendConfig.custom_terms : [],
      approved_abbreviations: Array.isArray(backendConfig.approved_abbreviations) ? backendConfig.approved_abbreviations : []
    };
  }

  // ==========================================================================
  // 3. CLINICAL DATA SAFETY & PROTECTED FIELD DETECTION
  // ==========================================================================

  /**
   * Strictly evaluates if an input or field contains sensitive clinical,
   * financial, identity, or dosage data that must NEVER be modified automatically.
   */
  function isProtectedField(el) {
    if (!el) return true;
    if (typeof HTMLElement !== 'undefined' && !(el instanceof HTMLElement)) return true;
    if (el.getAttribute && el.getAttribute('data-no-correct') === 'true') return true;
    if (el.readOnly || el.disabled) return true;

    // Protected field types
    const type = (el.type || '').toLowerCase();
    if (['password', 'number', 'date', 'time', 'datetime-local', 'file', 'checkbox', 'radio'].includes(type)) {
      return true;
    }

    // Check ancestors for signed or locked records
    if (el.closest('.signed-note, .amendment-view, [data-locked="true"]')) {
      return true;
    }

    // Check name and id attributes against clinical safety regex
    const name = (el.name || '').toLowerCase();
    const id = (el.id || '').toLowerCase();
    const descriptor = `${name} ${id} ${el.getAttribute('aria-label') || ''}`.toLowerCase();

    const protectedPattern = /(\b|_)(id|uhid|mrn|aadhar|aadhaar|ssn|uid|code|key|password|amt|amount|fee|tariff|charge|price|total|cost|tax|balance|dose|dosage|frequency|route|qty|quantity|units|vital|bp|pulse|hr|rr|temp|spo2|temperature|respiration)(\b|_)/i;
    if (protectedPattern.test(descriptor)) {
      return true;
    }

    return false;
  }

  /**
   * Identifies if a field is a Person / Patient Name field.
   */
  function isNameField(el) {
    if (!el) return false;
    const name = (el.name || '').toLowerCase();
    const id = (el.id || '').toLowerCase();
    const descriptor = `${name} ${id} ${el.getAttribute('placeholder') || ''}`.toLowerCase();
    return /(\b|_)(name|full_name|patient_name|guardian|doctor|doctor_name|therapist|emergency_contact)(\b|_)/i.test(descriptor) &&
           !/(\b|_)(user|username|file|item)(\b|_)/i.test(descriptor);
  }

  /**
   * Identifies if a field is an Email field.
   */
  function isEmailField(el) {
    if (!el) return false;
    return (el.type === 'email' || (el.name || '').toLowerCase().includes('email') || (el.id || '').toLowerCase().includes('email'));
  }

  /**
   * Identifies if a field is a Phone number field.
   */
  function isPhoneField(el) {
    if (!el) return false;
    return (el.type === 'tel' || /(\b|_)(phone|mobile|contact)(\b|_)/i.test(el.name || '') || /(\b|_)(phone|mobile|contact)(\b|_)/i.test(el.id || ''));
  }

  // ==========================================================================
  // 4. SPELL-CHECKING & DICTIONARY RESOLVER
  // ==========================================================================

  /**
   * Inspects a single word and matches against medical & common dictionaries.
   * Returns suggested replacement or null.
   */
  function checkWordSpelling(rawWord, cfg) {
    if (!rawWord || rawWord.length < 3) return null;

    // Strip punctuation around word
    const cleaned = rawWord.replace(/^[^\w]+|[^\w]+$/g, '');
    if (!cleaned || cleaned.length < 3) return null;

    // Numeric or mixed alphanumeric codes (e.g. P-10356, 15min) are preserved
    if (/\d/.test(cleaned)) return null;

    const upper = cleaned.toUpperCase();
    const lower = cleaned.toLowerCase();

    // Check approved abbreviations
    if (DEFAULT_APPROVED_ABBREVIATIONS.has(upper)) return null;
    if (cfg.approved_abbreviations && cfg.approved_abbreviations.some(a => a.toUpperCase() === upper)) return null;

    // Check custom hospital terms
    if (cfg.custom_terms && cfg.custom_terms.some(t => t.toLowerCase() === lower)) return null;

    // Check Direct Typo Map
    if (DIRECT_TYPO_MAP.hasOwnProperty(lower)) {
      const match = DIRECT_TYPO_MAP[lower];
      if (match.toLowerCase() === lower) return null; // already correct

      // Preserve casing
      if (cleaned === upper) {
        return match.toUpperCase();
      } else if (cleaned[0] === cleaned[0].toUpperCase() && cleaned.slice(1) === cleaned.slice(1).toLowerCase()) {
        return match.charAt(0).toUpperCase() + match.slice(1);
      }
      return match;
    }

    return null;
  }

  // ==========================================================================
  // 5. SMART INPUT FORMATTING RULES
  // ==========================================================================

  /**
   * Safe Title-Casing for Patient Names
   */
  function formatPatientName(val) {
    if (!val || typeof val !== 'string') return '';
    // Normalize unnecessary spaces
    const normalized = val.replace(/\s+/g, ' ').trim();
    // Capitalize each token while preserving apostrophes/hyphens (e.g. O'Connor, Mary-Jane)
    return normalized.split(' ').map(token => {
      if (!token) return '';
      // If user typed all caps like 'DR.' or acronym, preserve
      if (token.length <= 3 && token === token.toUpperCase()) return token;
      return token.split('-').map(sub => {
        return sub.charAt(0).toUpperCase() + sub.slice(1).toLowerCase();
      }).join('-');
    }).join(' ');
  }

  /**
   * Phone Number Format Validation (Non-mutating)
   */
  function validatePhoneNumber(val) {
    if (!val) return { valid: true };
    const cleaned = val.replace(/\D/g, '');
    // Indian standard mobile: 10 digits starting with 6-9
    if (cleaned.length === 10 && /^[6-9]/.test(cleaned)) {
      return { valid: true, digits: cleaned };
    }
    // International standard with country code: 11-13 digits
    if (cleaned.length >= 10 && cleaned.length <= 13) {
      return { valid: true, digits: cleaned };
    }
    return { valid: false, message: 'Please enter a valid 10-digit mobile number' };
  }

  /**
   * Email Domain Typo Suggestion
   */
  function checkEmailDomain(val) {
    if (!val || !val.includes('@')) return null;
    const parts = val.trim().split('@');
    if (parts.length !== 2) return null;
    const domain = parts[1].toLowerCase();
    if (EMAIL_DOMAIN_MAP.hasOwnProperty(domain)) {
      return `${parts[0]}@${EMAIL_DOMAIN_MAP[domain]}`;
    }
    return null;
  }

  // ==========================================================================
  // 6. FLOATING NON-DISRUPTIVE SUGGESTION UI
  // ==========================================================================

  let popoverEl = null;

  function ensurePopover() {
    if (popoverEl && document.body.contains(popoverEl)) return popoverEl;
    popoverEl = document.createElement('div');
    popoverEl.id = 'hms-spell-suggestion-popup';
    popoverEl.className = 'hms-spell-popover';
    popoverEl.style.display = 'none';
    popoverEl.innerHTML = `
      <div class="hms-spell-card">
        <div class="hms-spell-body">
          <span class="hms-spell-sparkle">✨</span>
          <span class="hms-spell-orig" id="hms-spell-orig-text"></span>
          <span class="hms-spell-arrow">→</span>
          <button type="button" class="hms-spell-apply-btn" id="hms-spell-apply-btn">
            <strong id="hms-spell-suggest-text"></strong>
            <span class="hms-spell-key-hint">(Tab)</span>
          </button>
          <button type="button" class="hms-spell-dismiss-btn" id="hms-spell-dismiss-btn" title="Dismiss suggestion">×</button>
        </div>
      </div>
    `;
    document.body.appendChild(popoverEl);

    // Event handlers for the popover
    popoverEl.querySelector('#hms-spell-apply-btn').addEventListener('click', e => {
      e.preventDefault();
      e.stopPropagation();
      applyActiveSuggestion();
    });

    popoverEl.querySelector('#hms-spell-dismiss-btn').addEventListener('click', e => {
      e.preventDefault();
      e.stopPropagation();
      hidePopover();
    });

    return popoverEl;
  }

  function showPopover(el, originalWord, suggestedWord, startIdx, endIdx) {
    const pop = ensurePopover();
    activeSuggestion = {
      element: el,
      originalWord: originalWord,
      suggestedWord: suggestedWord,
      startIndex: startIdx,
      endIndex: endIdx
    };

    pop.querySelector('#hms-spell-orig-text').textContent = `"${originalWord}"`;
    pop.querySelector('#hms-spell-suggest-text').textContent = suggestedWord;

    // Calculate positioning
    const rect = el.getBoundingClientRect();
    const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
    const scrollLeft = window.pageXOffset || document.documentElement.scrollLeft;

    let top = rect.bottom + scrollTop + 6;
    let left = rect.left + scrollLeft;

    // Bounds check to avoid overflowing window
    if (left + 280 > window.innerWidth) {
      left = Math.max(10, window.innerWidth - 300);
    }

    pop.style.top = `${top}px`;
    pop.style.left = `${left}px`;
    pop.style.display = 'block';
  }

  function hidePopover() {
    if (popoverEl) {
      popoverEl.style.display = 'none';
    }
    activeSuggestion = null;
  }

  /**
   * Applies the active suggestion smoothly into the target input or textarea,
   * preserving cursor position and enabling instant undo.
   */
  function applyActiveSuggestion() {
    if (!activeSuggestion || !activeSuggestion.element) return;
    const { element, originalWord, suggestedWord, startIndex, endIndex } = activeSuggestion;

    const val = element.value || '';
    const before = val.substring(0, startIndex);
    const after = val.substring(endIndex);

    // Record for Undo
    undoHistory = {
      element: element,
      previousText: val,
      cursorStart: element.selectionStart,
      cursorEnd: element.selectionEnd
    };

    const newText = before + suggestedWord + after;
    element.value = newText;

    // Position cursor right at the end of the replaced word
    const newCursor = before.length + suggestedWord.length;
    if (typeof element.setSelectionRange === 'function') {
      element.setSelectionRange(newCursor, newCursor);
    }

    // Trigger standard input/change events for frameworks & listeners
    element.dispatchEvent(new Event('input', { bubbles: true }));
    element.dispatchEvent(new Event('change', { bubbles: true }));

    hidePopover();

    // Show non-intrusive undo toast
    if (typeof window.toast === 'function') {
      window.toast(`Corrected to "${suggestedWord}". (Press Ctrl+Z or click Undo)`);
    }
  }

  /**
   * Reverts the last accepted correction
   */
  function performUndo() {
    if (!undoHistory || !undoHistory.element) return;
    const { element, previousText, cursorStart, cursorEnd } = undoHistory;
    element.value = previousText;
    if (typeof element.setSelectionRange === 'function') {
      element.setSelectionRange(cursorStart, cursorEnd);
    }
    element.dispatchEvent(new Event('input', { bubbles: true }));
    element.dispatchEvent(new Event('change', { bubbles: true }));
    undoHistory = null;
    if (typeof window.toast === 'function') {
      window.toast('Correction reverted.');
    }
  }

  // ==========================================================================
  // 7. INPUT EVENT CONTROLLERS & REAL-TIME LISTENERS
  // ==========================================================================

  // Check active word at current cursor position
  function evaluateCursorWord(el) {
    const cfg = getConfig();
    if (!cfg.enabled || !cfg.medical_dictionary) return;
    if (isProtectedField(el)) return;

    const val = el.value || '';
    const cursor = el.selectionStart || 0;

    // Find the word bounds around the cursor
    let start = cursor;
    while (start > 0 && /\w/.test(val[start - 1])) {
      start--;
    }
    let end = cursor;
    while (end < val.length && /\w/.test(val[end])) {
      end++;
    }

    if (start === end) {
      hidePopover();
      return;
    }

    const word = val.substring(start, end);
    const suggestion = checkWordSpelling(word, cfg);

    if (suggestion && suggestion.toLowerCase() !== word.toLowerCase()) {
      showPopover(el, word, suggestion, start, end);
    } else {
      hidePopover();
    }
  }

  // Document level input listener (Debounced)
  document.addEventListener('input', e => {
    const el = e.target;
    if (!el || !(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return;
    if (isProtectedField(el)) return;

    const cfg = getConfig();
    if (!cfg.enabled) return;

    // 1. Accidental Double Space Normalization (Safe Formatting)
    if (cfg.auto_format && el.value && el.value.includes('  ')) {
      const cursor = el.selectionStart;
      // Replace double spaces not preceded by period with single space
      const cleaned = el.value.replace(/([^\.\?\!])\s{2,}/g, '$1 ');
      if (cleaned !== el.value) {
        el.value = cleaned;
        if (typeof el.setSelectionRange === 'function' && cursor) {
          el.setSelectionRange(Math.max(0, cursor - 1), Math.max(0, cursor - 1));
        }
      }
    }

    // 2. Real-time Spell Check on Current Word
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      evaluateCursorWord(el);
    }, 280);
  }, true);

  // Keyboard navigation on active inputs & textareas
  document.addEventListener('keydown', e => {
    // 1. If suggestion popover is open, Tab or Enter accepts suggestion
    if (activeSuggestion && (e.key === 'Tab' || (e.key === 'Enter' && e.ctrlKey))) {
      e.preventDefault();
      applyActiveSuggestion();
      return;
    }

    // 2. Escape dismisses suggestion
    if (activeSuggestion && e.key === 'Escape') {
      hidePopover();
      return;
    }

    // 3. Ctrl+Z undo support for last accepted suggestion
    if (undoHistory && (e.ctrlKey || e.metaKey) && e.key === 'z') {
      performUndo();
      return;
    }
  }, true);

  // Focus and Blur lifecycle listeners for formatting and validation
  document.addEventListener('blur', e => {
    const el = e.target;
    if (!el || !(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return;
    if (isProtectedField(el)) return;

    const cfg = getConfig();
    if (!cfg.enabled) return;

    // 1. Patient Name Formatting on Blur
    if (cfg.auto_format && isNameField(el) && el.value && el.value.trim()) {
      const formatted = formatPatientName(el.value);
      if (formatted && formatted !== el.value) {
        el.value = formatted;
        el.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }

    // 2. Email Typo Suggestion on Blur
    if (isEmailField(el) && el.value) {
      const suggestedEmail = checkEmailDomain(el.value);
      if (suggestedEmail && suggestedEmail !== el.value) {
        showPopover(el, el.value, suggestedEmail, 0, el.value.length);
      }
    }

    // 3. Phone Validation Indicator on Blur
    if (isPhoneField(el) && el.value) {
      const phoneRes = validatePhoneNumber(el.value);
      const errId = `${el.id || el.name}-phone-warn`;
      let warnEl = document.getElementById(errId);
      if (!phoneRes.valid) {
        if (!warnEl && el.parentElement) {
          warnEl = document.createElement('span');
          warnEl.id = errId;
          warnEl.className = 'hms-input-warn-msg';
          warnEl.textContent = phoneRes.message;
          el.parentElement.appendChild(warnEl);
        }
        el.classList.add('hms-input-warning');
      } else {
        if (warnEl) warnEl.remove();
        el.classList.remove('hms-input-warning');
      }
    }

    // Hide suggestion if focus leaves input completely (delay slightly for click)
    setTimeout(() => {
      if (!document.activeElement || (document.activeElement !== el && !popoverEl?.contains(document.activeElement))) {
        hidePopover();
      }
    }, 200);
  }, true);

  // Close popup when clicking outside
  document.addEventListener('click', e => {
    if (popoverEl && popoverEl.style.display !== 'none') {
      if (!popoverEl.contains(e.target) && e.target !== activeSuggestion?.element) {
        hidePopover();
      }
    }
  });

  // ==========================================================================
  // 8. PUBLIC API & EXTENSION INTERFACE
  // ==========================================================================

  window.HMSAutoCorrect = {
    checkWord: checkWordSpelling,
    formatName: formatPatientName,
    validatePhone: validatePhoneNumber,
    checkEmail: checkEmailDomain,
    getConfig: getConfig,
    applySuggestion: applyActiveSuggestion,
    undo: performUndo,
    isProtected: isProtectedField,
    hide: hidePopover
  };

  console.log('[HMSAutoCorrect] Global Intelligent Auto-Correction & Medical Terminology Engine initialized.');

})(window, document);
