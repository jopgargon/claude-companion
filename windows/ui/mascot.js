/* Hand-crafted pure SVG Anthropic mascot in 9 expressive states (zero emojis). */

window.MascotRenderer = (() => {
  function sleepingSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="134" rx="40" ry="7" fill="#0F0E0C" opacity="0.65"/>

        <g class="zzz-1" fill="#9B9589" font-family="Segoe UI, sans-serif" font-weight="700" font-size="13">
          <text x="114" y="54">z</text>
        </g>
        <g class="zzz-2" fill="#B88773" font-family="Segoe UI, sans-serif" font-weight="700" font-size="16">
          <text x="122" y="40">Z</text>
        </g>
        <g class="zzz-3" fill="#D97757" font-family="Segoe UI, sans-serif" font-weight="700" font-size="11">
          <text x="108" y="34">z</text>
        </g>

        <g class="mascot-body-sleep">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#9E563E"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#9E563E"/>
          <rect x="26" y="78" width="14" height="28" rx="7" fill="#A95C42"/>
          <rect x="120" y="78" width="14" height="28" rx="7" fill="#A95C42"/>
          <rect x="36" y="50" width="88" height="72" rx="26" fill="#B86448"/>
          <path d="M56 56H104" stroke="#CE7C60" stroke-width="3" stroke-linecap="round" opacity="0.5"/>
          <path d="M74 50C74 42 86 42 86 50" fill="#B86448"/>
          <path d="M56 84C59 89 67 89 70 84" stroke="#1A1916" stroke-width="3.6" stroke-linecap="round"/>
          <path d="M90 84C93 89 101 89 104 84" stroke="#1A1916" stroke-width="3.6" stroke-linecap="round"/>
          <circle cx="80" cy="98" r="3" fill="#1A1916" opacity="0.75"/>
        </g>
      </svg>
    `;
  }

  function needProxySvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-shake">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#A85A3F"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#A85A3F"/>

          <!-- Right arm pointing straight DOWN toward the proxy input field -->
          <rect x="122" y="76" width="14" height="34" rx="7" fill="#C96B4C"/>
          <path d="M129 116V128M129 128L124 123M129 128L134 123" stroke="#E5A93C" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>

          <rect x="36" y="48" width="88" height="72" rx="26" fill="#D97757"/>
          <path d="M56 54H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 48C74 40 86 40 86 48" fill="#D97757"/>

          <path d="M54 68L69 65" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>
          <path d="M106 68L91 65" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>
          <ellipse cx="63" cy="79" rx="5.6" ry="6.5" fill="#1A1916"/>
          <circle cx="65" cy="77" r="2" fill="#F3EFE6"/>
          <ellipse cx="97" cy="79" rx="5.6" ry="6.5" fill="#1A1916"/>
          <circle cx="99" cy="77" r="2" fill="#F3EFE6"/>

          <path d="M70 97C74 93 78 99 82 95C85 92 88 97 90 96" stroke="#1A1916" stroke-width="3.2" stroke-linecap="round"/>

          <!-- Raised open STOP palm -->
          <g class="stop-palm" transform="translate(12, 58)">
            <rect x="6" y="14" width="22" height="22" rx="8" fill="#F0A58C" stroke="#1A1916" stroke-width="2.6"/>
            <rect x="7" y="4" width="4.5" height="14" rx="2.2" fill="#F0A58C" stroke="#1A1916" stroke-width="2"/>
            <rect x="12.5" y="2" width="4.5" height="16" rx="2.2" fill="#F0A58C" stroke="#1A1916" stroke-width="2"/>
            <rect x="18" y="3" width="4.5" height="15" rx="2.2" fill="#F0A58C" stroke="#1A1916" stroke-width="2"/>
            <rect x="23.5" y="6" width="4.5" height="13" rx="2.2" fill="#F0A58C" stroke="#1A1916" stroke-width="2"/>
            <rect x="2" y="18" width="8" height="4.8" rx="2.4" transform="rotate(-25 2 18)" fill="#F0A58C" stroke="#1A1916" stroke-width="2"/>
          </g>
        </g>
      </svg>
    `;
  }

  function askCleanSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-guard">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="24" y="74" width="14" height="26" rx="7" transform="rotate(10 31 87)" fill="#C96B4C"/>
          <rect x="36" y="46" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 52H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 46C74 38 86 38 86 46" fill="#D97757"/>

          <!-- Thoughtful inquisitive eyes -->
          <path d="M55 67L68 69" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>
          <path d="M91 66C95 63 101 63 105 66" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>
          <ellipse cx="62" cy="79" rx="5.6" ry="6.4" fill="#1A1916"/>
          <circle cx="64" cy="77" r="2" fill="#F3EFE6"/>
          <ellipse cx="96" cy="79" rx="5.6" ry="6.4" fill="#1A1916"/>
          <circle cx="98" cy="77" r="2" fill="#F3EFE6"/>

          <!-- Gentle smile -->
          <path d="M71 95C75 99 83 99 87 95" stroke="#1A1916" stroke-width="3.2" stroke-linecap="round"/>

          <!-- Pure vector broom / clean-sweep badge on the right -->
          <g transform="translate(98, 72)">
            <circle cx="22" cy="22" r="20" fill="#24221E" stroke="#E5A93C" stroke-width="2.8"/>
            <path d="M27 11L19 23" stroke="#F3EFE6" stroke-width="2.8" stroke-linecap="round"/>
            <path d="M13 24L25 29L21 35L10 29L13 24Z" fill="#E5A93C"/>
            <path d="M12 13L13 16L16 17L13 18L12 21L11 18L8 17L11 16L12 13Z" fill="#65B883"/>
          </g>
        </g>
      </svg>
    `;
  }

  function cleaningSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="136" rx="42" ry="7" fill="#0F0E0C" opacity="0.65"/>

        <!-- Flying dust puffs & old trace bits being swept away -->
        <g class="dust-1">
          <circle cx="26" cy="124" r="6.5" fill="#8A8377" opacity="0.7"/>
          <circle cx="34" cy="127" r="4.5" fill="#9B9589" opacity="0.55"/>
        </g>
        <g class="dust-2">
          <circle cx="134" cy="123" r="6" fill="#8A8377" opacity="0.7"/>
          <rect x="124" y="114" width="7" height="9" rx="1.5" transform="rotate(18 124 114)" stroke="#9B9589" stroke-width="1.6"/>
        </g>
        <g class="dust-3">
          <path d="M28 96L30 100L34 102L30 104L28 108L26 104L22 102L26 100L28 96Z" fill="#65B883"/>
        </g>

        <g class="mascot-body-sweep">
          <!-- Feet -->
          <rect x="52" y="113" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="113" width="16" height="16" rx="7" fill="#B85F42"/>

          <!-- Body -->
          <rect x="36" y="45" width="88" height="72" rx="26" fill="#D97757"/>
          <path d="M56 51H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 45C74 37 86 37 86 45" fill="#D97757"/>

          <!-- Determined focused eyes (> < / focused) -->
          <path d="M55 68L69 72" stroke="#1A1916" stroke-width="2.9" stroke-linecap="round"/>
          <path d="M105 68L91 72" stroke="#1A1916" stroke-width="2.9" stroke-linecap="round"/>
          <ellipse cx="63" cy="79" rx="5.2" ry="5.8" fill="#1A1916"/>
          <circle cx="64.6" cy="77.2" r="1.9" fill="#F3EFE6"/>
          <ellipse cx="97" cy="79" rx="5.2" ry="5.8" fill="#1A1916"/>
          <circle cx="98.6" cy="77.2" r="1.9" fill="#F3EFE6"/>

          <!-- Determined smile -->
          <path d="M72 93C76 97 84 97 88 93" stroke="#1A1916" stroke-width="3.2" stroke-linecap="round"/>

          <!-- Animated sweeping broom in front -->
          <g class="broom-swing">
            <rect x="26" y="76" width="13" height="24" rx="6.5" transform="rotate(-28 32 88)" fill="#C96B4C"/>
            <rect x="118" y="76" width="13" height="24" rx="6.5" transform="rotate(28 124 88)" fill="#C96B4C"/>
            <!-- Broom handle -->
            <path d="M98 76L62 122" stroke="#F3EFE6" stroke-width="4.2" stroke-linecap="round"/>
            <!-- Broom bristles -->
            <path d="M52 117L72 125L63 139L42 129L52 117Z" fill="#E5A93C" stroke="#1A1916" stroke-width="2" stroke-linejoin="round"/>
            <path d="M54 124L49 132M60 126L55 135M65 128L60 136" stroke="#1A1916" stroke-width="1.6" stroke-linecap="round"/>
          </g>
        </g>
      </svg>
    `;
  }

  function cleanedReadySvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <circle cx="80" cy="82" r="54" fill="#65B883" opacity="0.1"/>
        <ellipse cx="80" cy="135" rx="36" ry="6.5" fill="#0F0E0C" opacity="0.6"/>

        <!-- Fresh clean sparkles -->
        <path d="M26 44L28 49L33 51L28 53L26 58L24 53L19 51L24 49L26 44Z" fill="#65B883"/>
        <path d="M134 38L136 43L141 45L136 47L134 52L132 47L127 45L132 43L134 38Z" fill="#65B883"/>
        <path d="M128 66L129.2 69L132.2 70.2L129.2 71.4L128 74.4L126.8 71.4L123.8 70.2L126.8 69L128 66Z" fill="#F3EFE6"/>

        <g class="mascot-body-awake">
          <rect x="52" y="112" width="16" height="17" rx="7.5" fill="#BA5F41"/>
          <rect x="92" y="112" width="16" height="17" rx="7.5" fill="#BA5F41"/>
          <rect x="22" y="64" width="14" height="28" rx="7" transform="rotate(-18 29 78)" fill="#D97757"/>
          <rect x="124" y="64" width="14" height="28" rx="7" transform="rotate(18 131 78)" fill="#D97757"/>
          <rect x="36" y="45" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 51H104" stroke="#F0A58C" stroke-width="3.2" stroke-linecap="round" opacity="0.65"/>
          <path d="M74 45C74 36 86 36 86 45" fill="#D97757"/>

          <ellipse cx="63" cy="78" rx="5.8" ry="6.8" fill="#1A1916"/>
          <circle cx="65" cy="75.8" r="2.2" fill="#F3EFE6"/>
          <ellipse cx="97" cy="78" rx="5.8" ry="6.8" fill="#1A1916"/>
          <circle cx="99" cy="75.8" r="2.2" fill="#F3EFE6"/>

          <path d="M68 93C72 101 88 101 92 93" stroke="#1A1916" stroke-width="3.6" stroke-linecap="round"/>
        </g>
      </svg>
    `;
  }

  function searchingSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-search">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="24" y="56" width="14" height="28" rx="7" transform="rotate(-48 31 70)" fill="#C96B4C"/>
          <rect x="122" y="76" width="14" height="26" rx="7" transform="rotate(-12 129 89)" fill="#C96B4C"/>
          <rect x="36" y="46" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 52H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 46C74 38 86 38 86 46" fill="#D97757"/>

          <ellipse cx="63" cy="80" rx="8.5" ry="8.5" fill="#F3EFE6"/>
          <ellipse cx="97" cy="80" rx="8.5" ry="8.5" fill="#F3EFE6"/>
          <g class="eyes-dart">
            <circle cx="63" cy="80" r="4.6" fill="#1A1916"/>
            <circle cx="97" cy="80" r="4.6" fill="#1A1916"/>
          </g>

          <path d="M75 98C78 95 82 95 85 98" stroke="#1A1916" stroke-width="3.4" stroke-linecap="round"/>
        </g>
      </svg>
    `;
  }

  function missingClaudeSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="qmark-float">
          <path d="M128 38C128 32.5 136 32.5 136 38C136 41.5 132 42.5 132 46" stroke="#E5A93C" stroke-width="3.2" stroke-linecap="round"/>
          <circle cx="132" cy="52" r="2.2" fill="#E5A93C"/>
        </g>

        <g class="mascot-body-awake">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="16" y="64" width="14" height="28" rx="7" transform="rotate(-42 23 78)" fill="#D97757"/>
          <rect x="130" y="64" width="14" height="28" rx="7" transform="rotate(42 137 78)" fill="#D97757"/>
          <rect x="36" y="46" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 52H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 46C74 38 86 38 86 46" fill="#D97757"/>

          <path d="M55 66C59 63 65 63 69 66" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>
          <path d="M91 66C95 63 101 63 105 66" stroke="#1A1916" stroke-width="2.8" stroke-linecap="round"/>

          <ellipse cx="63" cy="79" rx="6" ry="7" fill="#1A1916"/>
          <circle cx="65" cy="76.8" r="2.2" fill="#F3EFE6"/>
          <ellipse cx="97" cy="79" rx="6" ry="7" fill="#1A1916"/>
          <circle cx="99" cy="76.8" r="2.2" fill="#F3EFE6"/>

          <ellipse cx="80" cy="97" rx="5" ry="5.8" fill="#1A1916"/>
        </g>
      </svg>
    `;
  }

  function installingSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-guard">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="24" y="72" width="14" height="27" rx="7" transform="rotate(12 31 85)" fill="#C96B4C"/>
          <rect x="36" y="46" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 52H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 46C74 38 86 38 86 46" fill="#D97757"/>

          <ellipse cx="62" cy="78" rx="5.6" ry="6.6" fill="#1A1916"/>
          <circle cx="64" cy="76" r="2" fill="#F3EFE6"/>
          <ellipse cx="96" cy="78" rx="5.6" ry="6.6" fill="#1A1916"/>
          <circle cx="98" cy="76" r="2" fill="#F3EFE6"/>
          <path d="M70 94C74 100 84 100 88 94" stroke="#1A1916" stroke-width="3.4" stroke-linecap="round"/>

          <g transform="translate(98, 76)">
            <circle cx="22" cy="22" r="20" fill="#24221E" stroke="#65B883" stroke-width="3"/>
            <path d="M22 12V27M22 27L16 21M22 27L28 21" stroke="#65B883" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M14 32H30" stroke="#65B883" stroke-width="2.8" stroke-linecap="round"/>
          </g>
        </g>
      </svg>
    `;
  }

  function wakingSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="134" rx="38" ry="7" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-awake">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#B85F42"/>
          <rect x="23" y="72" width="15" height="26" rx="7.5" transform="rotate(14 23 72)" fill="#C96B4C"/>
          <rect x="122" y="72" width="15" height="26" rx="7.5" transform="rotate(-14 137 72)" fill="#C96B4C"/>
          <rect x="36" y="46" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 52H104" stroke="#EA967A" stroke-width="3" stroke-linecap="round" opacity="0.6"/>
          <path d="M74 46C74 38 86 38 86 46" fill="#D97757"/>
          <ellipse cx="63" cy="80" rx="5.5" ry="6.5" fill="#1A1916"/>
          <circle cx="65" cy="78" r="2" fill="#F3EFE6"/>
          <ellipse cx="97" cy="80" rx="5.5" ry="6.5" fill="#1A1916"/>
          <circle cx="99" cy="78" r="2" fill="#F3EFE6"/>
          <ellipse cx="80" cy="96" rx="4.5" ry="5" fill="#1A1916"/>
        </g>
      </svg>
    `;
  }

  function activeSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <circle cx="80" cy="82" r="56" fill="#D97757" opacity="0.12"/>
        <ellipse cx="80" cy="136" rx="36" ry="6.5" fill="#0F0E0C" opacity="0.6"/>

        <path d="M26 42L28 47L33 49L28 51L26 56L24 51L19 49L24 47L26 42Z" fill="#65B883" opacity="0.9"/>
        <path d="M136 36L137.5 40L141.5 41.5L137.5 43L136 47L134.5 43L130.5 41.5L134.5 40L136 36Z" fill="#F3EFE6" opacity="0.75"/>

        <g class="mascot-body-awake">
          <rect x="52" y="112" width="16" height="17" rx="7.5" fill="#BA5F41"/>
          <rect x="92" y="112" width="16" height="17" rx="7.5" fill="#BA5F41"/>
          <rect x="20" y="54" width="14" height="30" rx="7" transform="rotate(-28 27 69)" fill="#D97757"/>
          <rect x="126" y="54" width="14" height="30" rx="7" transform="rotate(28 133 69)" fill="#D97757"/>
          <rect x="36" y="44" width="88" height="74" rx="26" fill="#D97757"/>
          <path d="M56 50H104" stroke="#F0A58C" stroke-width="3.2" stroke-linecap="round" opacity="0.65"/>
          <path d="M74 44C74 35 86 35 86 44" fill="#D97757"/>

          <ellipse cx="50" cy="89" rx="6.5" ry="3.8" fill="#F29B7E" opacity="0.55"/>
          <ellipse cx="110" cy="89" rx="6.5" ry="3.8" fill="#F29B7E" opacity="0.55"/>

          <g class="eye-blink">
            <ellipse cx="63" cy="78" rx="6" ry="7.2" fill="#1A1916"/>
            <circle cx="65.2" cy="75.5" r="2.3" fill="#F3EFE6"/>
            <ellipse cx="97" cy="78" rx="6" ry="7.2" fill="#1A1916"/>
            <circle cx="99.2" cy="75.5" r="2.3" fill="#F3EFE6"/>
          </g>

          <path d="M67 93C71 102 89 102 93 93" stroke="#1A1916" stroke-width="3.8" stroke-linecap="round"/>
        </g>
      </svg>
    `;
  }

  function claudeClosedSvg() {
    return `
      <svg class="mascot-svg" viewBox="0 0 160 160" fill="none" xmlns="http://www.w3.org/2000/svg">
        <ellipse cx="80" cy="135" rx="38" ry="6.5" fill="#0F0E0C" opacity="0.65"/>

        <g class="mascot-body-guard">
          <rect x="52" y="114" width="16" height="16" rx="7" fill="#A85A3F"/>
          <rect x="92" y="114" width="16" height="16" rx="7" fill="#A85A3F"/>
          <rect x="25" y="76" width="14" height="27" rx="7" fill="#C46A4B"/>
          <rect x="36" y="48" width="88" height="72" rx="26" fill="#D97757"/>
          <path d="M74 48C74 40 86 40 86 48" fill="#D97757"/>

          <ellipse cx="62" cy="79" rx="5.5" ry="6.2" fill="#1A1916"/>
          <circle cx="63.8" cy="77.2" r="2" fill="#F3EFE6"/>
          <ellipse cx="94" cy="79" rx="5.5" ry="6.2" fill="#1A1916"/>
          <circle cx="95.8" cy="77.2" r="2" fill="#F3EFE6"/>

          <path d="M54 69L69 72" stroke="#1A1916" stroke-width="3" stroke-linecap="round"/>
          <path d="M102 69L87 72" stroke="#1A1916" stroke-width="3" stroke-linecap="round"/>
          <path d="M71 96H86" stroke="#1A1916" stroke-width="3.4" stroke-linecap="round"/>

          <g transform="translate(98, 72)">
            <path d="M22 2L40 9V22.5C40 33.5 32.5 42.3 22 46C11.5 42.3 4 33.5 4 22.5V9L22 2Z" fill="#24221E" stroke="#E5A93C" stroke-width="3" stroke-linejoin="round"/>
            <rect x="20" y="13" width="4" height="15" rx="2" fill="#E5A93C"/>
            <circle cx="22" cy="34" r="2.4" fill="#E5A93C"/>
          </g>
        </g>
      </svg>
    `;
  }

  function render(stageEl, state) {
    if (state === "active") {
      stageEl.innerHTML = activeSvg();
    } else if (state === "need_proxy") {
      stageEl.innerHTML = needProxySvg();
    } else if (state === "ask_clean") {
      stageEl.innerHTML = askCleanSvg();
    } else if (state === "cleaning") {
      stageEl.innerHTML = cleaningSvg();
    } else if (state === "cleaned_ready") {
      stageEl.innerHTML = cleanedReadySvg();
    } else if (state === "searching") {
      stageEl.innerHTML = searchingSvg();
    } else if (state === "missing_claude") {
      stageEl.innerHTML = missingClaudeSvg();
    } else if (state === "installing") {
      stageEl.innerHTML = installingSvg();
    } else if (state === "waking") {
      stageEl.innerHTML = wakingSvg();
    } else if (state === "claude_closed") {
      stageEl.innerHTML = claudeClosedSvg();
    } else {
      stageEl.innerHTML = sleepingSvg();
    }
  }

  return { render };
})();
