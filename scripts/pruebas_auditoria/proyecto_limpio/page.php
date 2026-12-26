<?php
// PHP limpio
$paginas = ['inicio' => 'inicio.php', 'contacto' => 'contacto.php'];
header("Location: /inicio");
include($paginas[$_GET['page']] ?? 'inicio.php');
