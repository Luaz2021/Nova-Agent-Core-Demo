<?php
// PHP sembrado
header("Location: " . $_GET['next']);                           // open-redirect
include($_GET['page']);                                         // path-traversal
