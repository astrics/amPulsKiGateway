using System.Text;

namespace AiGateway.CSS.Api.Services;

internal static class CssCustomerRules20261211
{
    public const string Revision = "2026-12-11";

    public static string? Rule(int id) => id switch
    {
        34 => "Keine inhaltliche Angabe. Explizit vom Kunden bestaetigte Beispiele: 'Rien à déclarer', 'Rien a declarer', 'Nix spezielles' => ausschliesslich 34/Neutral. Fuer diese Beispiele match=true bei 34 und match=false bei 35, unabhaengig vom Zufriedenheitsscore. Die separate Formulierung 'Pour l’instant rien à redire' ist dagegen 35/Neutral.",
        35 => "Unklare oder inhaltlich unbestimmte Kommentare; 'on peut toujours faire mieux....' und 'Pour l’instant rien à redire' => 35/Neutral laut Kundenfreigabe. NICHT waehlen fuer 'Rien à déclarer' / 'Rien a declarer' / 'Nix spezielles': Diese ausdruecklichen Keine-Angabe-Beispiele sind ausschliesslich 34/Neutral. Die verschiedenen franzoesischen Formulierungen nicht gleichsetzen.",
        37 => "Leistungen allgemein. Auch blosse Nennungen von Auszahlung, Rueckzahlung, Rueckerstattung oder Abwicklung/Auszahlung ohne naehere Beschreibung: 37/Neutral. 'App und Auszahlungen' => 24/Neutral und 37/Neutral. Erst bei konkreter Uebernahme/Ablehnung 18, ausdruecklicher Dauer 19 oder beschriebenem Rueckforderungsprozess 36.",
        38 => "Service allgemein; auch allgemeine Kommunikation/Information ohne spezifischen Beratungs-, Kanal- oder Prozessbezug. 'gute Kommunikation' => 38/Positiv; 'kommunikation koennte besser sein' => 38/Negativ. Konkrete Antwortzeit, Beratung, Transparenz und Appfunktionen bleiben bei ihren spezifischen Codes; Kanalnennung allein ist keine Appbewertung.",
        _ => null
    };

    public static string? Boundary(int id) => id switch
    {
        18 => "Blosse Auszahlung/Rueckerstattung ohne konkrete Uebernahmeaussage ist 37/Neutral, nicht automatisch 18.",
        19 => "Nur ausdrueckliche Dauer oder Schnelligkeit der Leistungsabwicklung. Blosse Auszahlung/Rueckerstattung ist 37/Neutral, nicht 19 und nicht zusaetzlich 15 fuer denselben Vorgang.",
        32 => "'Keine negativen Erfahrungen gemacht' => 32/Positiv. 'Besser geht immer' und 'Pour l'instant rien a redire' bleiben 35/Neutral; KUZU rechtfertigt hier keine positive Umdeutung.",
        34 => "Bestaetigte 'Rien a declarer' / 'Nix spezielles' bleiben 34/Neutral. Nicht auf 'Pour l'instant rien a redire' uebertragen: diese Formulierung ist 35/Neutral.",
        35 => "'Rien à déclarer' ist KEIN Code 35: hier match=false, stattdessen 34/Neutral. Nur die anderen Kundenbeispiele besser geht immer und 'Pour l’instant rien à redire' sind 35/Neutral. Explizit keine negativen Erfahrungen ist 32/Positiv.",
        36 => "Nur erkennbarer Rueckforderungsprozess; blosse Auszahlung/Rueckzahlung ohne Beschreibung ist 37/Neutral.",
        37 => "Nur unspezifische Leistungen oder blosse Auszahlung; konkrete Uebernahme 18, Dauer 19, Rueckforderungsprozess 36. Nicht alle konkreten Leistungsaspekte zusaetzlich mit 37 doppeln.",
        _ => null
    };

    public static void AppendInstructions(StringBuilder builder)
    {
        builder.AppendLine("Kundenfreigabe 2026-12-11 (hat bei den folgenden Abgrenzungen Vorrang vor aelteren Beispielen):");
        builder.AppendLine("- Verbindliche Unterscheidung der aehnlichen Wortlaute: 'Rien à déclarer' => NUR 34/Neutral (34 match=true, 35 match=false); 'Pour l’instant rien à redire' => NUR 35/Neutral (35 match=true, 34 match=false). Beide Beispiele haben verschiedene, vom Kunden vorgegebene Codes. Keine semantische Zusammenlegung; ein hoher KUZU-Wert aendert diese Zuordnungen nicht.");
        builder.AppendLine("- Allgemeine Kommunikation ist Code 38: 'gute Kommunikation' => 38/Positiv; 'kommunikation koennte besser sein' => 38/Negativ.");
        builder.AppendLine("- Blosse Auszahlung/Rueckzahlung ohne Beschreibung ist Code 37/Neutral, NICHT 18, 19 oder 36. 'App und Auszahlungen' => 24/Neutral und 37/Neutral; 'Abwicklung, Auszahlung' => 37/Neutral.");
        builder.AppendLine("- 'on peut toujours faire mieux....' => 35/Neutral; 'Pour l'instant rien a redire' => 35/Neutral; 'Keine negativen Erfahrungen gemacht' => 32/Positiv.");
        builder.AppendLine("- Die aeltere Freigabe 'Rien a declarer' / 'Nix spezielles' => 34/Neutral bleibt bestehen. Nicht mit dem neuen Beispiel 'rien a redire' gleichsetzen.");
        builder.AppendLine("- Ohne Code ist keine erfolgreiche fachliche Kodierung: Wenn kein Sachthema verlaesslich passt, den zutreffenden Auffangcode 33/34/35 pruefen, keine Sachthemen erfinden; verbleibende Unsicherheit mit needsReview=true markieren.");
        builder.AppendLine("- JSON-Zeichen korrekt escapen, insbesondere Backslash als \\\\ und Anfuehrungszeichen als \\\" innerhalb von evidence. Belege muessen nach JSON-Dekodierung woertlich dem Original entsprechen.");
        builder.AppendLine();
    }
}
