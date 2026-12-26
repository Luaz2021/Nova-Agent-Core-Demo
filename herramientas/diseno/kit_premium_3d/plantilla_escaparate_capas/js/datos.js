// Los seis sabores. "fondo" = color medido en el borde de su foto (para que el rectángulo no se vea).
// Si una foto no carga (aún no generada), ese sabor se quita solo de la página.
window.SABORES = [
  { id: "medianoche", nombre: "Medianoche", sub: "negro 72 % y naranja confitada",
    desc: "Cacao de Tumaco tostado en el obrador y naranja confitada durante tres días. Amargo, largo y sin prisa.",
    fondo: "#210f08", tinta: "#f3e4cf", acento: "#e0913f", foto: "assets/flow/medianoche.webp" },
  { id: "turron", nombre: "Turrón", sub: "con leche, almendra y miel",
    desc: "Tableta con leche rellena de turrón de Jijona molido en casa, con almendra marcona y miel de romero.",
    fondo: "#9c5b1e", tinta: "#fff4e4", acento: "#ffe2a8", foto: "assets/flow/turron.webp" },
  { id: "pistacho", nombre: "Pistacho", sub: "blanco, pistacho y frambuesa",
    desc: "Chocolate blanco con crema de pistacho de Bronte y frambuesa liofilizada. La más pedida del año pasado.",
    fondo: "#113d29", tinta: "#eef3e8", acento: "#e8c46a", foto: "assets/flow/pistacho.webp" },
  { id: "granada", nombre: "Granada", sub: "blanco, granada y rosa",
    desc: "Chocolate blanco con granos de granada deshidratada y pétalos de rosa. Ácida, floral y muy de diciembre.",
    fondo: "#6e0a1d", tinta: "#fbe9ec", acento: "#f2c27a", foto: "assets/flow/granada.webp" },
  { id: "roscon", nombre: "Roscón", sub: "con leche, azahar y fruta escarchada",
    desc: "La tableta de Reyes: chocolate con leche, agua de azahar, naranja escarchada y almendra laminada.",
    fondo: "#15253f", tinta: "#eaf0fa", acento: "#f0c879", foto: "assets/flow/roscon.webp" },
  { id: "mazapan", nombre: "Mazapán", sub: "blanco, almendra de Toledo y canela",
    desc: "Chocolate blanco con mazapán de almendra de Toledo y un punto de canela de Ceilán.",
    fondo: "#eedec2", tinta: "#2b1a10", acento: "#8a4b1c", foto: "assets/flow/mazapan.webp" }
];
window.PRECIOS = { "100 g": 6.9, "250 g": 14.5, "500 g": 26 };
