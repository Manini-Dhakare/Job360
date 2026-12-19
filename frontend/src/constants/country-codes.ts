export interface CountryCodeOption {
  name: string;
  iso: string;
  dialCode: string;
}

export const DEFAULT_COUNTRY_ISO = "IN";

export const COUNTRY_CODES: CountryCodeOption[] = [
  { name: "Afghanistan", iso: "AF", dialCode: "+93" },
  { name: "Albania", iso: "AL", dialCode: "+355" },
  { name: "Algeria", iso: "DZ", dialCode: "+213" },
  { name: "American Samoa", iso: "AS", dialCode: "+1684" },
  { name: "Andorra", iso: "AD", dialCode: "+376" },
  { name: "Angola", iso: "AO", dialCode: "+244" },
  { name: "Anguilla", iso: "AI", dialCode: "+1264" },
  { name: "Antarctica", iso: "AQ", dialCode: "+672" },
  { name: "Antigua and Barbuda", iso: "AG", dialCode: "+1268" },
  { name: "Argentina", iso: "AR", dialCode: "+54" },
  { name: "Armenia", iso: "AM", dialCode: "+374" },
  { name: "Aruba", iso: "AW", dialCode: "+297" },
  { name: "Australia", iso: "AU", dialCode: "+61" },
  { name: "Austria", iso: "AT", dialCode: "+43" },
  { name: "Azerbaijan", iso: "AZ", dialCode: "+994" },
  { name: "Bahamas", iso: "BS", dialCode: "+1242" },
  { name: "Bahrain", iso: "BH", dialCode: "+973" },
  { name: "Bangladesh", iso: "BD", dialCode: "+880" },
  { name: "Barbados", iso: "BB", dialCode: "+1246" },
  { name: "Belarus", iso: "BY", dialCode: "+375" },
  { name: "Belgium", iso: "BE", dialCode: "+32" },
  { name: "Belize", iso: "BZ", dialCode: "+501" },
  { name: "Benin", iso: "BJ", dialCode: "+229" },
  { name: "Bermuda", iso: "BM", dialCode: "+1441" },
  { name: "Bhutan", iso: "BT", dialCode: "+975" },
  { name: "Bolivia", iso: "BO", dialCode: "+591" },
  { name: "Bosnia and Herzegovina", iso: "BA", dialCode: "+387" },
  { name: "Botswana", iso: "BW", dialCode: "+267" },
  { name: "Brazil", iso: "BR", dialCode: "+55" },
  { name: "British Indian Ocean Territory", iso: "IO", dialCode: "+246" },
  { name: "British Virgin Islands", iso: "VG", dialCode: "+1284" },
  { name: "Brunei", iso: "BN", dialCode: "+673" },
  { name: "Bulgaria", iso: "BG", dialCode: "+359" },
  { name: "Burkina Faso", iso: "BF", dialCode: "+226" },
  { name: "Burundi", iso: "BI", dialCode: "+257" },
  { name: "Cambodia", iso: "KH", dialCode: "+855" },
  { name: "Cameroon", iso: "CM", dialCode: "+237" },
  { name: "Canada", iso: "CA", dialCode: "+1" },
  { name: "Cape Verde", iso: "CV", dialCode: "+238" },
  { name: "Cayman Islands", iso: "KY", dialCode: "+1345" },
  { name: "Central African Republic", iso: "CF", dialCode: "+236" },
  { name: "Chad", iso: "TD", dialCode: "+235" },
  { name: "Chile", iso: "CL", dialCode: "+56" },
  { name: "China", iso: "CN", dialCode: "+86" },
  { name: "Christmas Island", iso: "CX", dialCode: "+61" },
  { name: "Cocos Islands", iso: "CC", dialCode: "+61" },
  { name: "Colombia", iso: "CO", dialCode: "+57" },
  { name: "Comoros", iso: "KM", dialCode: "+269" },
  { name: "Cook Islands", iso: "CK", dialCode: "+682" },
  { name: "Costa Rica", iso: "CR", dialCode: "+506" },
  { name: "Croatia", iso: "HR", dialCode: "+385" },
  { name: "Cuba", iso: "CU", dialCode: "+53" },
  { name: "Curacao", iso: "CW", dialCode: "+599" },
  { name: "Cyprus", iso: "CY", dialCode: "+357" },
  { name: "Czech Republic", iso: "CZ", dialCode: "+420" },
  { name: "Democratic Republic of the Congo", iso: "CD", dialCode: "+243" },
  { name: "Denmark", iso: "DK", dialCode: "+45" },
  { name: "Djibouti", iso: "DJ", dialCode: "+253" },
  { name: "Dominica", iso: "DM", dialCode: "+1767" },
  { name: "Dominican Republic", iso: "DO", dialCode: "+1809" },
  { name: "East Timor", iso: "TL", dialCode: "+670" },
  { name: "Ecuador", iso: "EC", dialCode: "+593" },
  { name: "Egypt", iso: "EG", dialCode: "+20" },
  { name: "El Salvador", iso: "SV", dialCode: "+503" },
  { name: "Equatorial Guinea", iso: "GQ", dialCode: "+240" },
  { name: "Eritrea", iso: "ER", dialCode: "+291" },
  { name: "Estonia", iso: "EE", dialCode: "+372" },
  { name: "Eswatini", iso: "SZ", dialCode: "+268" },
  { name: "Ethiopia", iso: "ET", dialCode: "+251" },
  { name: "Falkland Islands", iso: "FK", dialCode: "+500" },
  { name: "Faroe Islands", iso: "FO", dialCode: "+298" },
  { name: "Fiji", iso: "FJ", dialCode: "+679" },
  { name: "Finland", iso: "FI", dialCode: "+358" },
  { name: "France", iso: "FR", dialCode: "+33" },
  { name: "French Guiana", iso: "GF", dialCode: "+594" },
  { name: "French Polynesia", iso: "PF", dialCode: "+689" },
  { name: "Gabon", iso: "GA", dialCode: "+241" },
  { name: "Gambia", iso: "GM", dialCode: "+220" },
  { name: "Georgia", iso: "GE", dialCode: "+995" },
  { name: "Germany", iso: "DE", dialCode: "+49" },
  { name: "Ghana", iso: "GH", dialCode: "+233" },
  { name: "Gibraltar", iso: "GI", dialCode: "+350" },
  { name: "Greece", iso: "GR", dialCode: "+30" },
  { name: "Greenland", iso: "GL", dialCode: "+299" },
  { name: "Grenada", iso: "GD", dialCode: "+1473" },
  { name: "Guadeloupe", iso: "GP", dialCode: "+590" },
  { name: "Guam", iso: "GU", dialCode: "+1671" },
  { name: "Guatemala", iso: "GT", dialCode: "+502" },
  { name: "Guernsey", iso: "GG", dialCode: "+44" },
  { name: "Guinea", iso: "GN", dialCode: "+224" },
  { name: "Guinea-Bissau", iso: "GW", dialCode: "+245" },
  { name: "Guyana", iso: "GY", dialCode: "+592" },
  { name: "Haiti", iso: "HT", dialCode: "+509" },
  { name: "Honduras", iso: "HN", dialCode: "+504" },
  { name: "Hong Kong", iso: "HK", dialCode: "+852" },
  { name: "Hungary", iso: "HU", dialCode: "+36" },
  { name: "Iceland", iso: "IS", dialCode: "+354" },
  { name: "India", iso: "IN", dialCode: "+91" },
  { name: "Indonesia", iso: "ID", dialCode: "+62" },
  { name: "Iran", iso: "IR", dialCode: "+98" },
  { name: "Iraq", iso: "IQ", dialCode: "+964" },
  { name: "Ireland", iso: "IE", dialCode: "+353" },
  { name: "Isle of Man", iso: "IM", dialCode: "+44" },
  { name: "Israel", iso: "IL", dialCode: "+972" },
  { name: "Italy", iso: "IT", dialCode: "+39" },
  { name: "Ivory Coast", iso: "CI", dialCode: "+225" },
  { name: "Jamaica", iso: "JM", dialCode: "+1876" },
  { name: "Japan", iso: "JP", dialCode: "+81" },
  { name: "Jersey", iso: "JE", dialCode: "+44" },
  { name: "Jordan", iso: "JO", dialCode: "+962" },
  { name: "Kazakhstan", iso: "KZ", dialCode: "+7" },
  { name: "Kenya", iso: "KE", dialCode: "+254" },
  { name: "Kiribati", iso: "KI", dialCode: "+686" },
  { name: "Kosovo", iso: "XK", dialCode: "+383" },
  { name: "Kuwait", iso: "KW", dialCode: "+965" },
  { name: "Kyrgyzstan", iso: "KG", dialCode: "+996" },
  { name: "Laos", iso: "LA", dialCode: "+856" },
  { name: "Latvia", iso: "LV", dialCode: "+371" },
  { name: "Lebanon", iso: "LB", dialCode: "+961" },
  { name: "Lesotho", iso: "LS", dialCode: "+266" },
  { name: "Liberia", iso: "LR", dialCode: "+231" },
  { name: "Libya", iso: "LY", dialCode: "+218" },
  { name: "Liechtenstein", iso: "LI", dialCode: "+423" },
  { name: "Lithuania", iso: "LT", dialCode: "+370" },
  { name: "Luxembourg", iso: "LU", dialCode: "+352" },
  { name: "Macau", iso: "MO", dialCode: "+853" },
  { name: "Madagascar", iso: "MG", dialCode: "+261" },
  { name: "Malawi", iso: "MW", dialCode: "+265" },
  { name: "Malaysia", iso: "MY", dialCode: "+60" },
  { name: "Maldives", iso: "MV", dialCode: "+960" },
  { name: "Mali", iso: "ML", dialCode: "+223" },
  { name: "Malta", iso: "MT", dialCode: "+356" },
  { name: "Marshall Islands", iso: "MH", dialCode: "+692" },
  { name: "Martinique", iso: "MQ", dialCode: "+596" },
  { name: "Mauritania", iso: "MR", dialCode: "+222" },
  { name: "Mauritius", iso: "MU", dialCode: "+230" },
  { name: "Mayotte", iso: "YT", dialCode: "+262" },
  { name: "Mexico", iso: "MX", dialCode: "+52" },
  { name: "Micronesia", iso: "FM", dialCode: "+691" },
  { name: "Moldova", iso: "MD", dialCode: "+373" },
  { name: "Monaco", iso: "MC", dialCode: "+377" },
  { name: "Mongolia", iso: "MN", dialCode: "+976" },
  { name: "Montenegro", iso: "ME", dialCode: "+382" },
  { name: "Montserrat", iso: "MS", dialCode: "+1664" },
  { name: "Morocco", iso: "MA", dialCode: "+212" },
  { name: "Mozambique", iso: "MZ", dialCode: "+258" },
  { name: "Myanmar", iso: "MM", dialCode: "+95" },
  { name: "Namibia", iso: "NA", dialCode: "+264" },
  { name: "Nauru", iso: "NR", dialCode: "+674" },
  { name: "Nepal", iso: "NP", dialCode: "+977" },
  { name: "Netherlands", iso: "NL", dialCode: "+31" },
  { name: "New Caledonia", iso: "NC", dialCode: "+687" },
  { name: "New Zealand", iso: "NZ", dialCode: "+64" },
  { name: "Nicaragua", iso: "NI", dialCode: "+505" },
  { name: "Niger", iso: "NE", dialCode: "+227" },
  { name: "Nigeria", iso: "NG", dialCode: "+234" },
  { name: "Niue", iso: "NU", dialCode: "+683" },
  { name: "Norfolk Island", iso: "NF", dialCode: "+672" },
  { name: "North Korea", iso: "KP", dialCode: "+850" },
  { name: "North Macedonia", iso: "MK", dialCode: "+389" },
  { name: "Northern Mariana Islands", iso: "MP", dialCode: "+1670" },
  { name: "Norway", iso: "NO", dialCode: "+47" },
  { name: "Oman", iso: "OM", dialCode: "+968" },
  { name: "Pakistan", iso: "PK", dialCode: "+92" },
  { name: "Palau", iso: "PW", dialCode: "+680" },
  { name: "Palestine", iso: "PS", dialCode: "+970" },
  { name: "Panama", iso: "PA", dialCode: "+507" },
  { name: "Papua New Guinea", iso: "PG", dialCode: "+675" },
  { name: "Paraguay", iso: "PY", dialCode: "+595" },
  { name: "Peru", iso: "PE", dialCode: "+51" },
  { name: "Philippines", iso: "PH", dialCode: "+63" },
  { name: "Pitcairn", iso: "PN", dialCode: "+64" },
  { name: "Poland", iso: "PL", dialCode: "+48" },
  { name: "Portugal", iso: "PT", dialCode: "+351" },
  { name: "Puerto Rico", iso: "PR", dialCode: "+1787" },
  { name: "Qatar", iso: "QA", dialCode: "+974" },
  { name: "Republic of the Congo", iso: "CG", dialCode: "+242" },
  { name: "Reunion", iso: "RE", dialCode: "+262" },
  { name: "Romania", iso: "RO", dialCode: "+40" },
  { name: "Russia", iso: "RU", dialCode: "+7" },
  { name: "Rwanda", iso: "RW", dialCode: "+250" },
  { name: "Saint Barthelemy", iso: "BL", dialCode: "+590" },
  { name: "Saint Helena", iso: "SH", dialCode: "+290" },
  { name: "Saint Kitts and Nevis", iso: "KN", dialCode: "+1869" },
  { name: "Saint Lucia", iso: "LC", dialCode: "+1758" },
  { name: "Saint Martin", iso: "MF", dialCode: "+590" },
  { name: "Saint Pierre and Miquelon", iso: "PM", dialCode: "+508" },
  { name: "Saint Vincent and the Grenadines", iso: "VC", dialCode: "+1784" },
  { name: "Samoa", iso: "WS", dialCode: "+685" },
  { name: "San Marino", iso: "SM", dialCode: "+378" },
  { name: "Sao Tome and Principe", iso: "ST", dialCode: "+239" },
  { name: "Saudi Arabia", iso: "SA", dialCode: "+966" },
  { name: "Senegal", iso: "SN", dialCode: "+221" },
  { name: "Serbia", iso: "RS", dialCode: "+381" },
  { name: "Seychelles", iso: "SC", dialCode: "+248" },
  { name: "Sierra Leone", iso: "SL", dialCode: "+232" },
  { name: "Singapore", iso: "SG", dialCode: "+65" },
  { name: "Sint Maarten", iso: "SX", dialCode: "+1721" },
  { name: "Slovakia", iso: "SK", dialCode: "+421" },
  { name: "Slovenia", iso: "SI", dialCode: "+386" },
  { name: "Solomon Islands", iso: "SB", dialCode: "+677" },
  { name: "Somalia", iso: "SO", dialCode: "+252" },
  { name: "South Africa", iso: "ZA", dialCode: "+27" },
  { name: "South Korea", iso: "KR", dialCode: "+82" },
  { name: "South Sudan", iso: "SS", dialCode: "+211" },
  { name: "Spain", iso: "ES", dialCode: "+34" },
  { name: "Sri Lanka", iso: "LK", dialCode: "+94" },
  { name: "Sudan", iso: "SD", dialCode: "+249" },
  { name: "Suriname", iso: "SR", dialCode: "+597" },
  { name: "Svalbard and Jan Mayen", iso: "SJ", dialCode: "+47" },
  { name: "Sweden", iso: "SE", dialCode: "+46" },
  { name: "Switzerland", iso: "CH", dialCode: "+41" },
  { name: "Syria", iso: "SY", dialCode: "+963" },
  { name: "Taiwan", iso: "TW", dialCode: "+886" },
  { name: "Tajikistan", iso: "TJ", dialCode: "+992" },
  { name: "Tanzania", iso: "TZ", dialCode: "+255" },
  { name: "Thailand", iso: "TH", dialCode: "+66" },
  { name: "Togo", iso: "TG", dialCode: "+228" },
  { name: "Tokelau", iso: "TK", dialCode: "+690" },
  { name: "Tonga", iso: "TO", dialCode: "+676" },
  { name: "Trinidad and Tobago", iso: "TT", dialCode: "+1868" },
  { name: "Tunisia", iso: "TN", dialCode: "+216" },
  { name: "Turkey", iso: "TR", dialCode: "+90" },
  { name: "Turkmenistan", iso: "TM", dialCode: "+993" },
  { name: "Turks and Caicos Islands", iso: "TC", dialCode: "+1649" },
  { name: "Tuvalu", iso: "TV", dialCode: "+688" },
  { name: "U.S. Virgin Islands", iso: "VI", dialCode: "+1340" },
  { name: "Uganda", iso: "UG", dialCode: "+256" },
  { name: "Ukraine", iso: "UA", dialCode: "+380" },
  { name: "United Arab Emirates", iso: "AE", dialCode: "+971" },
  { name: "United Kingdom", iso: "GB", dialCode: "+44" },
  { name: "United States", iso: "US", dialCode: "+1" },
  { name: "Uruguay", iso: "UY", dialCode: "+598" },
  { name: "Uzbekistan", iso: "UZ", dialCode: "+998" },
  { name: "Vanuatu", iso: "VU", dialCode: "+678" },
  { name: "Vatican City", iso: "VA", dialCode: "+379" },
  { name: "Venezuela", iso: "VE", dialCode: "+58" },
  { name: "Vietnam", iso: "VN", dialCode: "+84" },
  { name: "Wallis and Futuna", iso: "WF", dialCode: "+681" },
  { name: "Western Sahara", iso: "EH", dialCode: "+212" },
  { name: "Yemen", iso: "YE", dialCode: "+967" },
  { name: "Zambia", iso: "ZM", dialCode: "+260" },
  { name: "Zimbabwe", iso: "ZW", dialCode: "+263" },
];

const PREFERRED_ISO_BY_DIAL_CODE: Record<string, string> = {
  "+1": "US",
  "+7": "RU",
  "+44": "GB",
  "+61": "AU",
  "+212": "MA",
  "+262": "RE",
  "+47": "NO",
  "+590": "GP",
  "+64": "NZ",
  "+672": "NF",
};

const BY_DIAL_CODE_DESC = [...COUNTRY_CODES].sort(
  (a, b) => b.dialCode.length - a.dialCode.length
);

export function getDialCodeForIso(iso: string): string {
  return (
    COUNTRY_CODES.find((c) => c.iso === iso)?.dialCode ||
    COUNTRY_CODES.find((c) => c.iso === DEFAULT_COUNTRY_ISO)?.dialCode ||
    "+91"
  );
}

export function findCountryIsoByDialCode(dialCode: string): string {
  const preferred = PREFERRED_ISO_BY_DIAL_CODE[dialCode];
  if (preferred) return preferred;
  return COUNTRY_CODES.find((c) => c.dialCode === dialCode)?.iso || DEFAULT_COUNTRY_ISO;
}

export function sanitizePhoneDigits(value: string): string {
  return value.replace(/[^0-9]/g, "").slice(0, 10);
}

const INVALID_SEQUENTIAL_PHONES = new Set(["0123456789", "1234567890"]);

export function getPhoneValidationError(value: string, countryIso?: string): string | null {
  const cleaned = value.trim();
  if (!/^[0-9]{10}$/.test(cleaned)) {
    return "Please enter a valid 10-digit mobile number (numbers only).";
  }
  if (/^([0-9])\1{9}$/.test(cleaned) || INVALID_SEQUENTIAL_PHONES.has(cleaned)) {
    return "Please enter a real mobile number (cannot be all identical or sequential digits).";
  }
  if (countryIso === "IN" && !/^[6-9][0-9]{9}$/.test(cleaned)) {
    return "Indian mobile numbers (+91) must be 10 digits starting with 6, 7, 8, or 9.";
  }
  if (cleaned.startsWith("0")) {
    return "Mobile number cannot start with 0.";
  }
  return null;
}

export function isValidTenDigitPhone(value: string, countryIso?: string): boolean {
  return getPhoneValidationError(value, countryIso) === null;
}

export function parsePhoneWithCountryCode(rawPhone?: string | null): {
  countryIso: string;
  localNumber: string;
} {
  const raw = (rawPhone || "").trim();
  if (!raw) {
    return { countryIso: DEFAULT_COUNTRY_ISO, localNumber: "" };
  }

  const spacedMatch = raw.match(/^(\+[1-9][0-9]{0,3})\s+(.+)$/);
  if (spacedMatch) {
    return {
      countryIso: findCountryIsoByDialCode(spacedMatch[1]),
      localNumber: spacedMatch[2].trim(),
    };
  }

  if (raw.startsWith("+")) {
    const matched = BY_DIAL_CODE_DESC.find((c) => raw.startsWith(c.dialCode));
    if (matched) {
      const rest = raw.slice(matched.dialCode.length).trim();
      return {
        countryIso: findCountryIsoByDialCode(matched.dialCode),
        localNumber: rest,
      };
    }
  }

  return { countryIso: DEFAULT_COUNTRY_ISO, localNumber: raw };
}
