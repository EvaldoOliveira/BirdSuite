<?php
################################################################################
# scripts/api.php - THE JSON API OF THE STATION
#
# PURPOSE:
#   A small JSON API for other programs and the companion: the request path chooses the answer (the latest
#   detections, the settings allowed, the station). No login for the reads, as the pages of an open station.
#
# DEPENDENCIES:
#   - scripts/common.php
#
# USAGE:
#   Referenced by homepage/index.php, scripts/lib/images.php
################################################################################

define('__ROOT__', dirname(dirname(__FILE__)));
require_once(__ROOT__ . '/scripts/common.php');

$config = get_config();
$requestUri = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$requestMethod = $_SERVER['REQUEST_METHOD'];

if ($requestMethod !== 'GET') {
	sendResponse405();
}

if (preg_match('#^/api/v1/image/(\S+)$#', $requestUri, $matches)) {
	$sci_name = urldecode($matches[1]);
	// a species name only, as scripts/species_image.php takes it (2026-11-14 review: any text went into the Wikipedia
	// address and was kept as a row of the picture database, without the login)
	$result = preg_match("/^[A-Za-z][A-Za-z .()'-]{1,80}$/D", $sci_name) ? species_picture($sci_name) : false;  // the drawing or the photo (owner 2026-11-18); the notifications ask here

	if ($result == false) {
		http_response_code(404);
		echo "Error 404! No image found!";
	} else {
		http_response_code(200);
		header('Content-Type: application/json');
		echo json_encode([
			"status" => "success",
			"message" => "successfully image data from database",
			"data" => $result
		]);
	}
} else {
	http_response_code(404);
	echo "Error 404! No route found!";
}

function sendResponse405() {
	http_response_code(405);
	echo json_encode(["message" => "Method Not Allowed"]);
	exit;  // (2026-11-14 review: the request went on to the routes below)
}
