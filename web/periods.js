const Periods = (() => {
  const modes = { calendar: "Calendar", geological: "Geological", archaeological: "Archaeological", eras: "Historical eras", dynasties: "Dynasties", civilizations: "Civilizations & empires" };
  const ranks = ["Eons", "Eras", "Periods", "Epochs"];
  const sources = {
    ics: { label: "ICS chart, 2026/06", url: "https://stratigraphy.org/chart/" },
    england: { label: "Historic England: full period list", url: "https://historicengland.org.uk/listing/the-list/historic-periods" },
    china: { label: "The Met: rulers of China", url: "https://www.metmuseum.org/it/toah/hd/chem/hd_chem.htm" },
    japan: { label: "The Met: rulers of Japan", url: "https://www.metmuseum.org/es/toah/hd/jaru/hd_jaru.htm" },
    europe: { label: "The Met: western and central Europe", url: "https://www.metmuseum.org/toah/ht/04/euw.html" },
    neolithic: { label: "The Met: Neolithic China", url: "https://www.metmuseum.org/de/essays/neolithic-period-in-china" },
  };
  const items = [];
  const slug = (label) => label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const yearDay = (year) => Calendar.daysFromCivil(Calendar.astronomicalFromHistorical(year), 1, 1);
  const yearLabel = (year) => year < 0 ? `${Math.abs(year).toLocaleString("en-US")} BCE` : `${year}${year < 1000 ? " CE" : ""}`;

  function geological(label, older, younger, rank, parent = null) {
    const maDay = (ma) => ma === 0 ? Calendar.daysFromCivil(Calendar.PRESENT_YEAR + 1, 1, 1) : Calendar.daysFromCivil(1950 - Math.round(ma * 1e6), 1, 1);
    items.push({ id: slug(label), label, mode: "geological", region: "Global", rank, parent: parent && slug(parent), start: maDay(older), end: maDay(younger), range: `${older}–${younger} Ma`, source: sources.ics });
  }

  // Boundaries adapted from the ICS 2026/06 chart, © International Commission on Stratigraphy, 2026 (CC BY 4.0).
  [
    ["Hadean",4567,4031], ["Archean",4031,2500], ["Proterozoic",2500,538.8], ["Phanerozoic",538.8,0],
  ].forEach((row) => geological(...row, 0));
  [
    ["Eoarchean",4031,3600,"Archean"], ["Paleoarchean",3600,3200,"Archean"], ["Mesoarchean",3200,2800,"Archean"], ["Neoarchean",2800,2500,"Archean"],
    ["Paleoproterozoic",2500,1600,"Proterozoic"], ["Mesoproterozoic",1600,1000,"Proterozoic"], ["Neoproterozoic",1000,538.8,"Proterozoic"],
    ["Paleozoic",538.8,251.902,"Phanerozoic"], ["Mesozoic",251.902,66,"Phanerozoic"], ["Cenozoic",66,0,"Phanerozoic"],
  ].forEach(([label,start,end,parent]) => geological(label,start,end,1,parent));
  [
    ["Siderian",2500,2300,"Paleoproterozoic"], ["Rhyacian",2300,2050,"Paleoproterozoic"], ["Orosirian",2050,1800,"Paleoproterozoic"], ["Statherian",1800,1600,"Paleoproterozoic"],
    ["Calymmian",1600,1400,"Mesoproterozoic"], ["Ectasian",1400,1200,"Mesoproterozoic"], ["Stenian",1200,1000,"Mesoproterozoic"],
    ["Tonian",1000,720,"Neoproterozoic"], ["Cryogenian",720,635,"Neoproterozoic"], ["Ediacaran",635,538.8,"Neoproterozoic"],
    ["Cambrian",538.8,486.85,"Paleozoic"], ["Ordovician",486.85,443.1,"Paleozoic"], ["Silurian",443.1,419.62,"Paleozoic"], ["Devonian",419.62,358.86,"Paleozoic"],
    ["Carboniferous",358.86,298.9,"Paleozoic"], ["Permian",298.9,251.902,"Paleozoic"],
    ["Triassic",251.902,201.4,"Mesozoic"], ["Jurassic",201.4,143.1,"Mesozoic"], ["Cretaceous",143.1,66,"Mesozoic"],
    ["Paleogene",66,23.04,"Cenozoic"], ["Neogene",23.04,2.58,"Cenozoic"], ["Quaternary",2.58,0,"Cenozoic"],
  ].forEach(([label,start,end,parent]) => geological(label,start,end,2,parent));
  [
    ["Terreneuvian",538.8,521,"Cambrian"], ["Cambrian Series 2",521,506.5,"Cambrian"], ["Miaolingian",506.5,497,"Cambrian"], ["Furongian",497,486.85,"Cambrian"],
    ["Early Ordovician",486.85,471.3,"Ordovician"], ["Middle Ordovician",471.3,458.2,"Ordovician"], ["Late Ordovician",458.2,443.1,"Ordovician"],
    ["Llandovery",443.1,432.9,"Silurian"], ["Wenlock",432.9,426.7,"Silurian"], ["Ludlow",426.7,422.7,"Silurian"], ["Pridoli",422.7,419.62,"Silurian"],
    ["Early Devonian",419.62,393.47,"Devonian"], ["Middle Devonian",393.47,382.31,"Devonian"], ["Late Devonian",382.31,358.86,"Devonian"],
    ["Early Mississippian",358.86,346.7,"Carboniferous"], ["Middle Mississippian",346.7,330.3,"Carboniferous"], ["Late Mississippian",330.3,323.4,"Carboniferous"],
    ["Early Pennsylvanian",323.4,315.2,"Carboniferous"], ["Middle Pennsylvanian",315.2,307,"Carboniferous"], ["Late Pennsylvanian",307,298.9,"Carboniferous"],
    ["Cisuralian",298.9,274.4,"Permian"], ["Guadalupian",274.4,259.857,"Permian"], ["Lopingian",259.857,251.902,"Permian"],
    ["Early Triassic",251.902,247,"Triassic"], ["Middle Triassic",247,237,"Triassic"], ["Late Triassic",237,201.4,"Triassic"],
    ["Early Jurassic",201.4,174.7,"Jurassic"], ["Middle Jurassic",174.7,161.5,"Jurassic"], ["Late Jurassic",161.5,143.1,"Jurassic"],
    ["Early Cretaceous",143.1,100.5,"Cretaceous"], ["Late Cretaceous",100.5,66,"Cretaceous"],
    ["Paleocene",66,56,"Paleogene"], ["Eocene",56,33.9,"Paleogene"], ["Oligocene",33.9,23.04,"Paleogene"],
    ["Miocene",23.04,5.333,"Neogene"], ["Pliocene",5.333,2.58,"Neogene"], ["Pleistocene",2.58,0.0117,"Quaternary"], ["Holocene",0.0117,0,"Quaternary"],
  ].forEach(([label,start,end,parent]) => geological(label,start,end,3,parent));

  function historical(mode, region, source, rows) {
    rows.forEach(([label, first, last, qid]) => items.push({ id: `${mode}-${slug(region)}-${slug(label)}`, label, mode, region, rank: 0, parent: null, start: yearDay(first), end: yearDay(last), range: `${yearLabel(first)} – ${yearLabel(last)}`, source: typeof source === "string" ? sources[source] : source, qid }));
  }
  historical("archaeological", "England", "england", [
    ["Palaeolithic",-1000000,-10000], ["Mesolithic",-10000,-4000], ["Neolithic",-4000,-2200], ["Bronze Age",-2600,-700], ["Iron Age",-800,43],
  ]);
  historical("archaeological", "Western & central Europe", "europe", [
    ["Bronze Age cultures",-2500,-800], ["Urnfield culture",-1200,-800], ["Hallstatt culture",-750,-450], ["La Tène cultures",-450,1],
  ]);
  historical("archaeological", "China", "neolithic", [["Neolithic",-10000,-2000]]);
  historical("eras", "England", "england", [
    ["Roman Britain",43,410], ["Early Medieval",410,1066], ["Medieval",1066,1540], ["Post-medieval",1540,1901],
    ["Elizabethan",1558,1603], ["Georgian",1714,1830], ["Victorian",1837,1901], ["20th century",1901,2000],
  ]);
  historical("dynasties", "England", "england", [["Tudor",1485,1603], ["Stuart",1603,1714], ["Hanoverian",1714,1837]]);
  historical("dynasties", "China", "china", [
    ["Shang dynasty",-1600,-1050], ["Zhou dynasty",-1050,-256], ["Qin dynasty",-221,-206], ["Han dynasty",-206,220,"Q7209"],
    ["Western Jin dynasty",265,317], ["Sui dynasty",581,618], ["Tang dynasty",618,906,"Q9683"], ["Liao dynasty",907,1125],
    ["Song dynasty",960,1279], ["Yuan dynasty",1279,1368], ["Ming dynasty",1368,1644,"Q9903"], ["Qing dynasty",1644,1911,"Q8733"],
  ]);
  historical("eras", "China", "china", [["Spring and Autumn",-770,-475], ["Warring States",-475,-221], ["Six Dynasties",220,589], ["Northern and Southern Dynasties",386,589], ["Five Dynasties",907,960]]);
  historical("eras", "Japan", "japan", [
    ["Asuka",538,710], ["Nara",710,794], ["Heian",794,1185], ["Kamakura",1185,1333], ["Nanbokucho",1336,1392],
    ["Muromachi",1392,1573], ["Momoyama",1573,1615], ["Edo",1615,1868,"Q184963"], ["Meiji",1868,1912,"Q3125096"], ["Taisho",1912,1926], ["Showa",1926,1989],
  ]);

  historical("civilizations", "North Africa", {"label": "Wikidata: Ancient Egypt", "url": "https://www.wikidata.org/wiki/Q11768"}, [["Ancient Egypt", -4000, -30, "Q11768"]]);
  historical("civilizations", "Mediterranean", {"label": "Wikidata: Roman Republic", "url": "https://www.wikidata.org/wiki/Q17167"}, [["Roman Republic", -509, -27, "Q17167"]]);
  historical("civilizations", "Mediterranean", {"label": "Wikidata: Roman Empire", "url": "https://www.wikidata.org/wiki/Q2277"}, [["Roman Empire", -27, 395, "Q2277"]]);
  historical("civilizations", "Mediterranean", {"label": "Wikidata: Byzantine Empire", "url": "https://www.wikidata.org/wiki/Q12544"}, [["Byzantine Empire", 395, 1453, "Q12544"]]);
  historical("civilizations", "Mediterranean", {"label": "Wikidata: Western Roman Empire", "url": "https://www.wikidata.org/wiki/Q42834"}, [["Western Roman Empire", 395, 476, "Q42834"]]);
  historical("civilizations", "West Asia", {"label": "Wikidata: Achaemenid Empire", "url": "https://www.wikidata.org/wiki/Q389688"}, [["Achaemenid Empire", -550, -330, "Q389688"]]);
  historical("civilizations", "West Asia", {"label": "Wikidata: Ottoman Empire", "url": "https://www.wikidata.org/wiki/Q12560"}, [["Ottoman Empire", 1299, 1922, "Q12560"]]);
  historical("civilizations", "South Asia", {"label": "Wikidata: Maurya empire", "url": "https://www.wikidata.org/wiki/Q62943"}, [["Maurya empire", -322, -185, "Q62943"]]);
  historical("civilizations", "Central Asia", {"label": "Wikidata: Mongol Empire", "url": "https://www.wikidata.org/wiki/Q12557"}, [["Mongol Empire", 1206, 1368, "Q12557"]]);
  historical("civilizations", "Andes", {"label": "Wikidata: Inca Empire", "url": "https://www.wikidata.org/wiki/Q28573"}, [["Inca Empire", 1438, 1533, "Q28573"]]);
  historical("eras", "Europe", {"label": "Wikidata: Middle Ages", "url": "https://www.wikidata.org/wiki/Q12554"}, [["Middle Ages", 476, 1500, "Q12554"]]);
  historical("eras", "Europe", {"label": "Wikidata: Age of Discovery", "url": "https://www.wikidata.org/wiki/Q133641"}, [["Age of Discovery", 1500, 1800, "Q133641"]]);
  historical("eras", "Europe", {"label": "Wikidata: Scientific Revolution", "url": "https://www.wikidata.org/wiki/Q214078"}, [["Scientific Revolution", 1543, 1687, "Q214078"]]);
  historical("eras", "Europe", {"label": "Wikidata: Industrial Revolution", "url": "https://www.wikidata.org/wiki/Q2269"}, [["Industrial Revolution", 1760, 1820, "Q2269"]]);

  function catalogue(mode, regions = []) {
    return items.filter((item) => item.mode === mode && (!regions.length || regions.includes(item.region)));
  }

  function context(mode, regions, start, span, selected = null) {
    const pool = catalogue(mode, regions);
    const center = start + span / 2;
    let focus = pool.find((item) => item.id === selected && item.end > start && item.start < start + span && item.end - item.start >= span / 2);
    if (!focus && mode === "geological") {
      focus = pool.filter((item) => item.start <= center && item.end > center && item.end - item.start >= span * 0.75)
        .sort((a,b) => (a.end-a.start) - (b.end-b.start))[0];
    }
    const parents = [];
    for (let parent = focus && items.find((item) => item.id === focus.parent); parent; parent = items.find((item) => item.id === parent.parent)) parents.unshift(parent);
    const rank = mode === "geological" ? focus ? Math.min(3, focus.rank + (pool.some((item) => item.parent === focus.id) ? 1 : 0)) : 0 : 0;
    return { pool, focus, parents, rank };
  }

  function rows(pool, start, span, rank = 0) {
    const groups = new Map();
    for (const item of pool.filter((item) => item.rank === rank && item.end > start && item.start < start + span).sort((a,b) => a.start-b.start || b.end-a.end)) {
      const group = item.mode === "geological" ? ranks[rank] : item.region;
      if (!groups.has(group)) groups.set(group, []);
      const lanes = groups.get(group);
      let lane = lanes.find((lane) => lane[lane.length-1].end <= item.start);
      if (!lane) { lane = []; lanes.push(lane); }
      lane.push(item);
    }
    return [...groups].map(([label, lanes]) => ({ label, lanes }));
  }

  function isPeriod(event) {
    const label = event.title.toLowerCase().replace(/^beginning of /, "");
    return items.some((item) => item.label.toLowerCase() === label || (item.qid && event.id.startsWith(`wikidata:${item.qid}:span`))) || /^\d+(st|nd|rd|th) (century|millennium)( bce)?$/.test(label);
  }

  return { modes, ranks, sources, items, catalogue, context, rows, isPeriod };
})();
